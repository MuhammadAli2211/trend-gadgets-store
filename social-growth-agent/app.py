from __future__ import annotations

import base64
import binascii
import html
import io
import json
import os
import secrets
import sqlite3
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo

from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse

load_dotenv()

APP_NAME = os.getenv("APP_NAME", "Cart2Door Social Growth Agent")
API_BASE = os.getenv("CART2DOOR_API_URL", "https://trend-gadgets-api.vercel.app/api").rstrip("/")
MONGODB_URI = (os.getenv("MONGODB_URI") or os.getenv("MONGO_URI") or "").strip()
MONGODB_DATABASE = os.getenv("MONGODB_DATABASE", "test").strip()
DB_PATH = Path(os.getenv("DATABASE_PATH", "./data/social_growth.db"))
if not MONGODB_URI:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
app = FastAPI(title=APP_NAME, version="0.5.0")

DEFAULT_KEYWORDS = [
    "gadgets", "electronics", "mobile accessories", "online shopping",
    "tech deals", "home gadgets", "stationery", "toys", "gifts",
    "kitchen products", "pakistan", "karachi", "lahore",
]

# MongoDB stores the SQLite database file in GridFS. This preserves the existing,
# well-tested SQL data layer while keeping all agent state in the user's MongoDB
# cluster. The dedicated GridFS bucket does not touch Cart2Door collections.
_mongo_client = None
_mongo_lock = __import__("threading").RLock()


def _mongo_storage():
    global _mongo_client
    from pymongo import MongoClient
    if _mongo_client is None:
        _mongo_client = MongoClient(MONGODB_URI, serverSelectionTimeoutMS=10000)
        _mongo_client.admin.command("ping")
    database = _mongo_client[MONGODB_DATABASE]
    from gridfs import GridFSBucket
    return database, GridFSBucket(database, bucket_name="social_growth_agent")


@contextmanager
def db():
    if not MONGODB_URI:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()
        return

    with _mongo_lock:
        database, bucket = _mongo_storage()
        state = database["social_growth_agent_state"].find_one({"_id": "sqlite_snapshot"})
        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        try:
            if state and state.get("file_id"):
                snapshot = bucket.open_download_stream(state["file_id"]).read()
                conn.deserialize(snapshot)
            yield conn
            conn.commit()
            snapshot = conn.serialize()
            new_file_id = bucket.upload_from_stream(
                f"social-growth-agent-{datetime.now(timezone.utc).timestamp()}.sqlite3",
                io.BytesIO(snapshot),
                metadata={"purpose": "Cart2Door Social Growth Agent SQLite snapshot"},
            )
            state_collection = database["social_growth_agent_state"]
            old_file_id = state.get("file_id") if state else None
            if state:
                result = state_collection.update_one(
                    {"_id": "sqlite_snapshot", "revision": state.get("revision", 0)},
                    {"$set": {"file_id": new_file_id, "updated_at": datetime.now(timezone.utc)},
                     "$inc": {"revision": 1}},
                )
                if result.matched_count != 1:
                    bucket.delete(new_file_id)
                    raise RuntimeError("MongoDB agent data changed concurrently; retry this action.")
            else:
                try:
                    state_collection.insert_one({
                        "_id": "sqlite_snapshot", "file_id": new_file_id,
                        "revision": 1, "updated_at": datetime.now(timezone.utc),
                    })
                except Exception:
                    bucket.delete(new_file_id)
                    raise
            if old_file_id:
                bucket.delete(old_file_id)
        finally:
            conn.close()


def init_db() -> None:
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS prospects (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL, url TEXT NOT NULL,
                kind TEXT NOT NULL CHECK(kind IN ('group','page','creator','community')),
                notes TEXT DEFAULT '', score INTEGER NOT NULL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'research'
                    CHECK(status IN ('research','review','approved','dismissed')),
                created_at TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS products (
                product_id TEXT PRIMARY KEY, name TEXT NOT NULL,
                description TEXT DEFAULT '', price REAL NOT NULL DEFAULT 0,
                category TEXT DEFAULT '', tags TEXT DEFAULT '[]',
                product_url TEXT DEFAULT '', synced_at TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS generated_posts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id TEXT NOT NULL,
                platform TEXT NOT NULL CHECK(platform IN ('facebook','instagram')),
                run_date TEXT NOT NULL,
                caption TEXT NOT NULL,
                handoff_url TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'ready_for_review'
                    CHECK(status IN ('ready_for_review','sent_to_studio','dismissed')),
                created_at TEXT NOT NULL,
                UNIQUE(product_id, platform, run_date)
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS manual_posts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                caption TEXT NOT NULL,
                post_url TEXT DEFAULT '',
                product_id TEXT DEFAULT '',
                created_at TEXT NOT NULL
            )
        """)
        manual_columns = {row["name"] for row in conn.execute("PRAGMA table_info(manual_posts)")}
        if "product_id" not in manual_columns:
            conn.execute("ALTER TABLE manual_posts ADD COLUMN product_id TEXT DEFAULT ''")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS audit_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                action TEXT NOT NULL, details TEXT NOT NULL, created_at TEXT NOT NULL
            )
        """)


def log(action: str, details: str) -> None:
    with db() as conn:
        conn.execute(
            "INSERT INTO audit_log(action,details,created_at) VALUES(?,?,?)",
            (action, details[:500], datetime.now(timezone.utc).isoformat()),
        )


def is_allowed_social_url(value: str) -> bool:
    """Allow only public HTTPS Facebook/Instagram URLs in the review queue."""
    try:
        parsed = urllib.parse.urlsplit(value.strip())
        host = (parsed.hostname or "").casefold().rstrip(".")
        return (
            parsed.scheme.casefold() == "https"
            and host in {
                "facebook.com", "www.facebook.com", "m.facebook.com", "fb.com",
                "instagram.com", "www.instagram.com",
            }
            and parsed.username is None
            and parsed.password is None
            and parsed.port in (None, 443)
            and bool(parsed.path)
        )
    except ValueError:
        return False


def score_prospect(name: str, notes: str, kind: str) -> int:
    """Heuristic relevance score only; it does not estimate audience size or guarantee reach."""
    text = f"{name} {notes}".casefold()
    with db() as conn:
        product_terms: list[str] = []
        for row in conn.execute("SELECT name,category,tags FROM products"):
            product_terms.extend([row["name"], row["category"], *json.loads(row["tags"] or "[]")])

    # Count distinct meaningful matches, avoiding inflated scores from repeated words.
    keywords = {str(k).strip().casefold() for k in [*DEFAULT_KEYWORDS, *product_terms] if str(k).strip()}
    matched = {word for word in keywords if len(word) > 2 and word in text}
    score = min(len(matched) * 7, 49)

    if any(word in text for word in ("buy", "sell", "deals", "shopping", "marketplace", "online store")):
        score += 15
    if any(word in text for word in ("pakistan", "karachi", "lahore", "islamabad", "rawalpindi", "faisalabad")):
        score += 15
    if kind in {"group", "community"}:
        score += 6
    if kind == "page" and any(word in text for word in ("shop", "store", "brand", "official")):
        score += 6

    # Obvious spam / engagement-bait signals reduce priority for manual review.
    if any(word in text for word in ("free followers", "follow for follow", "crypto giveaway", "adult content")):
        score -= 25
    return max(0, min(score, 100))


def fetch_store_products() -> list[dict]:
    all_products: list[dict] = []
    offset = 0
    page_size = 40
    while offset < 1000:
        query = urllib.parse.urlencode({"limit": page_size, "offset": offset})
        url = f"{API_BASE}/public/products?{query}"
        request = urllib.request.Request(
            url, headers={"Accept": "application/json", "User-Agent": "Cart2Door-Growth-Agent/0.2"}
        )
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"Cart2Door product API could not be reached: {exc}") from exc
        if not payload.get("success") or not isinstance(payload.get("products"), list):
            raise RuntimeError("Cart2Door returned an unexpected product response.")
        batch = payload["products"]
        all_products.extend(batch)
        if not payload.get("hasMore") or not batch:
            break
        offset += len(batch)
    return all_products


def sync_products() -> dict:
    products = fetch_store_products()
    synced_at = datetime.now(timezone.utc).isoformat()
    with db() as conn:
        for item in products:
            product_id = str(item.get("_id") or item.get("id") or "")
            name = str(item.get("name") or "").strip()
            if not product_id or not name:
                continue
            tags = item.get("tags") if isinstance(item.get("tags"), list) else []
            conn.execute("""
                INSERT INTO products(product_id,name,description,price,category,tags,product_url,synced_at)
                VALUES(?,?,?,?,?,?,?,?)
                ON CONFLICT(product_id) DO UPDATE SET
                  name=excluded.name, description=excluded.description,
                  price=excluded.price, category=excluded.category,
                  tags=excluded.tags, product_url=excluded.product_url,
                  synced_at=excluded.synced_at
            """, (
                product_id, name, str(item.get("description") or "")[:4000],
                float(item.get("price") or 0), str(item.get("category") or ""),
                json.dumps(tags[:20]), f"{os.getenv('CART2DOOR_STORE_URL','https://trend-gadgets-storefront.vercel.app').rstrip('/')}/product/{product_id}",
                synced_at,
            ))
    log("products_synced", f"Synced {len(products)} active Cart2Door products.")
    return {"synced": len(products), "synced_at": synced_at}


def build_dashboard_handoff_url(product_id: str, caption: str, platform: str) -> str:
    """Build a prefilled link to Cart2Door's authenticated Content Studio."""
    safe_platform = platform if platform in {"facebook", "instagram"} else "facebook"
    query = urllib.parse.urlencode({
        "product": str(product_id),
        "type": "caption",
        "platform": safe_platform,
        "caption": caption,
    })
    store_url = os.getenv(
        "CART2DOOR_STORE_URL",
        "https://trend-gadgets-storefront.vercel.app",
    ).rstrip("/")
    return f"{store_url}/admin-dashboard/content/add?{query}"


def build_product_caption(product: sqlite3.Row, platform: str) -> str:
    """Create a copy-ready product post using only verified catalog fields."""
    name = str(product["name"]).strip()
    price = float(product["price"] or 0)
    description = " ".join(str(product["description"] or "").split())
    product_url = str(product["product_url"]).strip()
    phone = "".join(ch for ch in os.getenv("WHATSAPP_NUMBER", "") if ch.isdigit())
    whatsapp_url = f"https://wa.me/{phone}" if phone else ""

    lines = [name, f"Price: Rs. {price:,.0f}"]
    if description:
        lines.extend(["", description[:700]])
    if whatsapp_url:
        lines.extend(["", f"Order on WhatsApp: {whatsapp_url}"])
    else:
        lines.extend(["", "Order on WhatsApp: Configure WHATSAPP_NUMBER in .env"])
    lines.extend(["", f"Product link: {product_url}"])
    hashtags = "#Cart2Door #OnlineShoppingPakistan"
    if platform == "instagram":
        hashtags += " #PakistanShopping #ShopOnline"
    lines.extend(["", hashtags])
    return "\n".join(lines)


@app.get("/content/{product_id}", response_class=HTMLResponse)
def product_content(product_id: str):
    with db() as conn:
        product = conn.execute("SELECT * FROM products WHERE product_id=?", (product_id,)).fetchone()
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found. Sync products first.")

    esc = lambda value: html.escape(str(value or ""), quote=True)
    facebook_caption = build_product_caption(product, "facebook")
    instagram_caption = build_product_caption(product, "instagram")
    return HTMLResponse(f"""<!doctype html><html><head><meta charset='utf-8'>
    <meta name='viewport' content='width=device-width,initial-scale=1'>
    <title>Post content · {esc(product['name'])}</title>
    <style>body{{font:15px Arial,sans-serif;max-width:850px;margin:30px auto;padding:0 16px;color:#17202a}}
    textarea{{width:100%;min-height:190px;padding:12px;box-sizing:border-box;border:1px solid #ccd2d8;border-radius:8px;font:14px Arial}}
    button,a{{display:inline-block;padding:10px 14px;border-radius:6px;margin:8px 8px 8px 0}}
    button{{background:#176b45;color:white;border:0;cursor:pointer}}a{{background:#eee;color:#17202a;text-decoration:none}}
    </style></head><body><a href='/'>← Dashboard</a><h1>{esc(product['name'])}</h1>
    <p>Price: Rs. {product['price']:,.0f}</p>
    <h2>Facebook caption</h2><textarea readonly>{esc(facebook_caption)}</textarea>
    <button onclick="navigator.clipboard.writeText(document.getElementById('fb').value)" id="fb-copy">Copy Facebook caption</button>
    <h2>Instagram caption</h2><textarea id='ig' readonly>{esc(instagram_caption)}</textarea>
    <button onclick="navigator.clipboard.writeText(document.getElementById('ig').value)">Copy Instagram caption</button>
    <textarea id='fb' hidden>{esc(facebook_caption)}</textarea>
    <p><a href='{esc(build_dashboard_handoff_url(product['product_id'], facebook_caption, 'facebook'))}'>Continue in Cart2Door Content Studio (Facebook)</a></p>
    <p><a href='{esc(build_dashboard_handoff_url(product['product_id'], instagram_caption, 'instagram'))}'>Continue in Cart2Door Content Studio (Instagram)</a></p>
    <p class='muted'>This opens the authenticated Cart2Door dashboard with product and caption prefilled. Review it, add media if needed, and save as a draft; nothing is published automatically.</p>
    </body></html>""")


def product_ideas(products: list[sqlite3.Row]) -> list[dict]:
    ideas = []
    for product in products:
        category = product["category"] or "online shopping"
        tags = json.loads(product["tags"] or "[]")
        terms = list(dict.fromkeys([category, *tags, *product["name"].split()]))
        ideas.append({
            "name": product["name"], "category": category,
            "price": product["price"], "url": product["product_url"],
            "keywords": terms[:8],
            "audience": f"People interested in {category.lower()}, deals and online shopping in Pakistan",
            "note": "Suggested audience hypothesis; not verified demographic targeting.",
        })
    return ideas


def search_public_web(query: str) -> list[dict]:
    """Read Bing public RSS search results; no Facebook login or private scraping."""
    url = "https://www.bing.com/search?format=rss&q=" + urllib.parse.quote(query)
    request = urllib.request.Request(url, headers={"Accept": "application/rss+xml, application/xml", "User-Agent": "Cart2Door-Growth-Agent/0.3"})
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            xml_data = response.read(1_000_000)
    except (urllib.error.URLError, TimeoutError) as exc:
        log("public_research_search_failed", f"Bing RSS query failed: {exc}")
        return []
    try:
        root = ET.fromstring(xml_data)
    except ET.ParseError:
        log("public_research_search_failed", "Bing RSS returned invalid XML.")
        return []
    results = []
    for item in root.findall(".//item")[:10]:
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        description = " ".join((item.findtext("description") or "").split())
        if title and is_allowed_social_url(link):
            results.append({"name": title[:180], "url": link[:500], "notes": description[:800]})
    return results


def classify_public_destination(url: str, requested_kind: str) -> str | None:
    """Keep public search results in the destination class actually requested."""
    try:
        parsed = urllib.parse.urlsplit(url)
        host = (parsed.hostname or "").casefold().removeprefix("www.")
        path = parsed.path.casefold().rstrip("/")
    except ValueError:
        return None
    if host == "instagram.com":
        if requested_kind != "page":
            return None
        reserved = {"", "p", "reel", "reels", "stories", "explore", "accounts", "direct", "about"}
        first = path.strip("/").split("/", 1)[0] if path else ""
        return "page" if first not in reserved else None
    if host not in {"facebook.com", "m.facebook.com", "fb.com"}:
        return None
    if requested_kind == "group":
        return "group" if path.startswith("/groups/") else None
    if requested_kind == "page":
        reserved = ("/groups/", "/watch", "/marketplace", "/events", "/help", "/login", "/photo", "/posts/")
        return None if any(path.startswith(prefix) for prefix in reserved) else "page"
    return None


def discover_public_prospects(max_queries: int = 8) -> dict:
    """Discover indexed public Facebook groups, Facebook Pages and Instagram profiles from store topics."""
    with db() as conn:
        products = conn.execute("SELECT name,category,tags FROM products ORDER BY category,name").fetchall()
    topics, seen = [], set()
    for product in products:
        for term in [product["category"], *json.loads(product["tags"] or "[]"), product["name"]]:
            term = " ".join(str(term or "").split()).strip()
            if len(term) >= 3 and term.casefold() not in seen:
                seen.add(term.casefold())
                topics.append(term)
    if not topics:
        topics = ["online shopping gadgets Pakistan", "mobile accessories Pakistan"]
    candidates = []
    searches = 0
    for topic in topics[:max_queries]:
        queries = [
            ("group", f'site:facebook.com/groups "{topic}" Pakistan'),
            ("page", f'site:facebook.com "{topic}" Pakistan shop page'),
            ("page", f'site:instagram.com "{topic}" Pakistan shop'),
        ]
        for requested_kind, query in queries:
            searches += 1
            for result in search_public_web(query):
                url = result["url"].split("?")[0].rstrip("/")
                if not is_allowed_social_url(url):
                    continue
                actual_kind = classify_public_destination(url, requested_kind)
                if actual_kind is None:
                    continue
                notes = f"Found via public web search for {topic}. Search type: {requested_kind}. {result['notes']}"
                candidates.append({"name": result["name"], "url": url, "kind": actual_kind, "notes": notes})
    added = 0
    with db() as conn:
        for item in candidates:
            if conn.execute("SELECT id FROM prospects WHERE url=?", (item["url"],)).fetchone():
                continue
            score = score_prospect(item["name"], item["notes"], item["kind"])
            conn.execute("INSERT INTO prospects(name,url,kind,notes,score,status,created_at) VALUES(?,?,?,?,?,'review',?)",
                (item["name"][:180], item["url"][:500], item["kind"], item["notes"][:1000], score, datetime.now(timezone.utc).isoformat()))
            added += 1
    log("public_prospects_discovered", f"Found {len(candidates)} indexed candidates; added {added} new prospects for review.")
    return {"found": len(candidates), "added": added, "queries": searches}

def run_daily_automation() -> dict:
    """Sync products and prepare one FB + IG handoff per product/day."""
    sync_result = sync_products()
    today = datetime.now(ZoneInfo("Asia/Karachi")).date().isoformat()
    created = 0
    with db() as conn:
        products = conn.execute("SELECT * FROM products ORDER BY category,name").fetchall()
        for product in products:
            for platform in ("facebook", "instagram"):
                caption = build_product_caption(product, platform)
                handoff = build_dashboard_handoff_url(product["product_id"], caption, platform)
                cursor = conn.execute("""
                    INSERT OR IGNORE INTO generated_posts
                    (product_id,platform,run_date,caption,handoff_url,status,created_at)
                    VALUES(?,?,?,?,?,'ready_for_review',?)
                """, (product["product_id"], platform, today, caption, handoff,
                      datetime.now(timezone.utc).isoformat()))
                created += cursor.rowcount
    log("daily_automation_completed",
        f"Synced {sync_result['synced']} products; prepared {created} new FB/IG handoffs for {today}.")
    return {"synced_products": sync_result["synced"], "new_draft_handoffs": created, "run_date": today}


AGENT_USERNAME = os.getenv("AGENT_USERNAME", "cart2door-admin")
AGENT_PASSWORD = os.getenv("AGENT_PASSWORD", "")
CRON_SECRET = os.getenv("CRON_SECRET", "")


@app.middleware("http")
async def protect_hosted_dashboard(request: Request, call_next):
    # Vercel Cron authenticates with its Bearer secret in the route itself.
    if request.url.path in {"/health", "/cron/daily"}:
        return await call_next(request)

    if os.getenv("VERCEL") == "1":
        if not AGENT_PASSWORD:
            return PlainTextResponse("AGENT_PASSWORD is not configured.", status_code=503)
        authorization = request.headers.get("authorization", "")
        try:
            scheme, encoded = authorization.split(" ", 1)
            credentials = base64.b64decode(encoded, validate=True).decode("utf-8")
        except (ValueError, UnicodeDecodeError, binascii.Error):
            scheme, credentials = "", ""
        expected = f"{AGENT_USERNAME}:{AGENT_PASSWORD}"
        if scheme.casefold() != "basic" or not secrets.compare_digest(credentials, expected):
            return PlainTextResponse(
                "Authentication required.",
                status_code=401,
                headers={"WWW-Authenticate": 'Basic realm="Cart2Door Social Growth Agent"'},
            )
    return await call_next(request)


@app.on_event("startup")
def startup() -> None:
    if os.getenv("VERCEL") == "1" and not MONGODB_URI:
        raise RuntimeError("MONGODB_URI must be configured for Vercel deployment.")
    init_db()


@app.get("/cron/daily")
def vercel_daily_cron(request: Request):
    authorization = request.headers.get("authorization", "")
    expected = f"Bearer {CRON_SECRET}" if CRON_SECRET else ""
    if not expected or not secrets.compare_digest(authorization, expected):
        raise HTTPException(status_code=401, detail="Unauthorized cron request.")
    try:
        return {"success": True, **run_daily_automation()}
    except RuntimeError as exc:
        log("daily_automation_failed", str(exc))
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/research/run")
def run_public_research():
    discover_public_prospects()
    return RedirectResponse("/", status_code=303)


@app.post("/automation/run")
def run_automation_now():
    try:
        run_daily_automation()
    except RuntimeError as exc:
        log("daily_automation_failed", str(exc))
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return RedirectResponse("/", status_code=303)


@app.get("/health")
def health():
    with db() as conn:
        count = conn.execute("SELECT COUNT(*) FROM products").fetchone()[0]
    return {"status": "ok", "version": "0.4.0", "synced_products": count, "mode": "public-research-and-authorized-publishing-handoff"}


@app.get("/diagnostics/catalog")
def catalog_diagnostics():
    """Read-only live connectivity check for the Cart2Door public product API."""
    try:
        products = fetch_store_products()
    except RuntimeError as exc:
        log("catalog_check_failed", str(exc))
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    sample = products[0] if products else {}
    return {
        "success": True,
        "api_base": API_BASE,
        "reachable": True,
        "active_products_returned": len(products),
        "sample_fields": sorted(sample.keys()),
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "note": "Read-only check; no local products were changed.",
    }


@app.post("/sync-products")
def sync_products_route():
    try:
        result = sync_products()
        return {"success": True, **result}
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get("/", response_class=HTMLResponse)
def dashboard():
    with db() as conn:
        products = conn.execute("SELECT * FROM products ORDER BY category,name").fetchall()
        prospects = conn.execute("SELECT * FROM prospects ORDER BY score DESC,id DESC").fetchall()
        logs = conn.execute("SELECT * FROM audit_log ORDER BY id DESC LIMIT 8").fetchall()
        generated_posts = conn.execute("""
            SELECT generated_posts.*, products.name AS product_name
            FROM generated_posts LEFT JOIN products USING(product_id)
            WHERE generated_posts.status='ready_for_review'
            ORDER BY generated_posts.created_at DESC LIMIT 40
        """).fetchall()

    esc = lambda value: html.escape(str(value or ""), quote=True)
    product_rows = "".join(
        f"<tr><td>{esc(p['name'])}</td><td>{esc(p['category'])}</td>"
        f"<td>Rs. {p['price']:,.0f}</td><td>{esc(', '.join(json.loads(p['tags'] or '[]')))}</td>"
        f"<td><a href='{esc(p['product_url'])}' target='_blank' rel='noopener'>Open product</a> · <a href='/content/{esc(p['product_id'])}'>Create post</a></td></tr>"
        for p in products
    ) or "<tr><td colspan='5'>Products not synced yet. Click Sync products.</td></tr>"

    ideas = product_ideas(products)
    idea_rows = "".join(
        f"<article class='idea'><b>{esc(i['name'])}</b> — {esc(i['audience'])}"
        f"<p>Search topics: {esc(', '.join(i['keywords']))}</p>"
        f"<small>{esc(i['note'])}</small></article>" for i in ideas
    ) or "<p>Sync products to generate audience ideas.</p>"

    # Build practical search phrases from real catalog data. Include product names
    # as well as category/tags so narrowly named products are not missed.
    search_queries = []
    seen_queries = set()
    for product in products:
        raw_terms = [product["name"], product["category"], *json.loads(product["tags"] or "[]")]
        for raw in raw_terms:
            term = " ".join(str(raw or "").split()).strip(" -|,")
            normalized = term.casefold()
            if len(term) >= 3 and normalized not in seen_queries:
                seen_queries.add(normalized)
                search_queries.append(term)
    if not search_queries:
        search_queries = ["mobile accessories", "home gadgets", "online shopping"]

    audience_search_rows = []
    for term in search_queries[:20]:
        phrase = f'"{term}" Pakistan'
        group_queries = [
            (f'{phrase} Facebook groups', "Facebook"),
            (f'site:facebook.com/groups {phrase}', "Google"),
            (f'{term} buy sell community Pakistan', "Buy/Sell"),
        ]
        page_queries = [
            (f'{phrase} Facebook page', "Facebook"),
            (f'site:facebook.com {phrase} page', "Google"),
            (f'{term} Pakistan Instagram shop', "Instagram"),
        ]
        group_links = " · ".join(
            f"<a href='https://www.google.com/search?q={urllib.parse.quote(query)}' target='_blank' rel='noopener'>{label}</a>"
            for query, label in group_queries
        )
        page_links = " · ".join(
            f"<a href='https://www.google.com/search?q={urllib.parse.quote(query)}' target='_blank' rel='noopener'>{label}</a>"
            for query, label in page_queries
        )
        fb_group = urllib.parse.quote(f"{term} Pakistan")
        fb_page = urllib.parse.quote(f"{term} Pakistan")
        group_links += f" · <a href='https://www.facebook.com/search/groups/?q={fb_group}' target='_blank' rel='noopener'>FB search</a>"
        page_links += f" · <a href='https://www.facebook.com/search/pages/?q={fb_page}' target='_blank' rel='noopener'>FB search</a>"
        audience_search_rows.append(
            f"<tr><td>{esc(term)}</td><td>{group_links}</td><td>{page_links}</td></tr>"
        )
    audience_search_html = "".join(audience_search_rows)

    prospect_rows = "".join(
        f"<tr><td>{esc(p['name'])}</td><td>{esc(p['kind'])}</td>"
        f"<td><a href='{esc(p['url'])}' target='_blank' rel='noopener'>Open</a></td>"
        f"<td>{p['score']}/100</td><td>{esc(p['status'])}</td><td>{esc(p['notes'])}</td>"
        f"<td><form method='post' action='/prospects/{p['id']}/status'>"
        "<select name='status'><option value='research'>research</option>"
        "<option value='review'>review</option><option value='approved'>approved</option>"
        "<option value='dismissed'>dismissed</option></select><button>Save</button></form></td></tr>"
        for p in prospects
    ) or "<tr><td colspan='7'>No groups or Pages added yet. Add public URLs you find.</td></tr>"

    generated_rows = "".join(
        f"<tr><td>{esc(p['product_name'] or p['product_id'])}</td><td>{esc(p['platform'])}</td>"
        f"<td>{esc(p['run_date'])}</td><td><a href='{esc(p['handoff_url'])}' target='_blank' rel='noopener'>Open prefilled Content Studio</a></td>"
        f"<td>{esc(p['status'])}</td></tr>"
        for p in generated_posts
    ) or "<tr><td colspan='5'>No draft handoffs yet. Run automation now or wait for the daily run.</td></tr>"

    log_rows = "".join(
        f"<li><b>{esc(x['action'])}</b> — {esc(x['details'])} <small>{esc(x['created_at'])}</small></li>"
        for x in logs
    ) or "<li>No activity yet.</li>"

    return HTMLResponse(f"""<!doctype html><html><head><meta charset='utf-8'>
    <meta name='viewport' content='width=device-width,initial-scale=1'><title>{esc(APP_NAME)}</title>
    <style>
    body{{font:15px Arial,sans-serif;max-width:1150px;margin:30px auto;padding:0 16px;color:#17202a}}
    h1{{margin-bottom:4px}}.muted,small{{color:#667085}}.notice{{background:#fff7e6;padding:12px;border-radius:8px;margin:18px 0}}
    form.add{{display:grid;grid-template-columns:1fr 1fr 140px 2fr auto;gap:8px;margin:16px 0}}
    input,select,button{{padding:10px;border:1px solid #ccd2d8;border-radius:6px}}button{{cursor:pointer;background:#176b45;color:white;border:0}}
    table{{border-collapse:collapse;width:100%;font-size:14px}}th,td{{padding:10px;border-bottom:1px solid #e5e7eb;text-align:left;vertical-align:top}}
    .idea{{padding:12px 0;border-bottom:1px solid #e5e7eb}}.sync{{margin:10px 0 20px}}
    @media(max-width:750px){{form.add{{grid-template-columns:1fr}}table{{display:block;overflow-x:auto}}}}
    </style></head><body>
    <h1>{esc(APP_NAME)}</h1><p class='muted'>Separate Cart2Door workspace · v0.3.0</p>
    <div class='notice'><b>Safe mode:</b> Product data is read from the public Cart2Door catalog.
    This tool suggests audiences and scores manually supplied public group/Page links.
    It does not scrape Facebook, send friend requests, mass-follow, DM, or auto-post to groups.</div>
    <p><a href='/share-kit'>Open Manual Post Sharing Kit</a></p>
    <h2>1. Cart2Door product connection</h2>
    <form class='sync' method='get' action='/diagnostics/catalog'><button type='submit'>Test live API connection</button></form>
    <form class='sync' method='post' action='/sync-products'><button type='submit'>Sync products from Cart2Door</button></form>
    <p class='muted'>Synced products: {len(products)} · Store API: {esc(API_BASE)}</p>
    <table><thead><tr><th>Product</th><th>Category</th><th>Price</th><th>Tags</th><th>Links / content</th></tr></thead><tbody>{product_rows}</tbody></table>
    <h2>2. Daily content automation</h2>
    <p class='muted'>Runs daily at {esc(os.getenv("AUTOMATION_HOUR_PK", "9"))}:{esc(os.getenv("AUTOMATION_MINUTE_PK", "0"))} Pakistan time. Syncs products and prepares Facebook + Instagram caption handoffs.</p>
    <form class='sync' method='post' action='/automation/run'><button type='submit'>Run automation now</button></form>
    <table><thead><tr><th>Product</th><th>Platform</th><th>Date (PKT)</th><th>Next action</th><th>Status</th></tr></thead><tbody>{generated_rows}</tbody></table>
    <h2>3. Product-based audience ideas</h2>{idea_rows}
    <h2>4. Audience Finder — search suggestions</h2>
    <p class='muted'>Searches are generated from your synced product categories and tags. Open a search, review public group/Page rules and activity yourself, then add suitable results to the review list below. This MVP does not scrape Facebook or auto-join/share.</p>
    <table><thead><tr><th>Product topic</th><th>Find groups</th><th>Find Pages</th></tr></thead><tbody>{audience_search_html}</tbody></table>
    <h2>5. Automatic public audience research</h2>
    <p class='muted'>Searches indexed public web results using synced product categories/tags and stores matching Facebook group/Page URLs in the review queue. Results are unverified; check each destination's rules and relevance before sharing.</p>
    <form class='sync' method='post' action='/research/run'><button type='submit'>Find public groups &amp; Pages automatically</button></form>
    <h2>6. Add public groups / Pages for review</h2>
    <form class='add' method='post' action='/prospects'>
      <input name='name' placeholder='Group/Page name' required>
      <input name='url' type='url' placeholder='Public URL' required>
      <select name='kind'><option value='group'>Group</option><option value='page'>Page</option>
      <option value='creator'>Creator</option><option value='community'>Community</option></select>
      <input name='notes' placeholder='Topics, location, activity, rules...'>
      <button type='submit'>Add & score</button>
    </form>
    <table><thead><tr><th>Name</th><th>Type</th><th>Link</th><th>Fit</th><th>Status</th><th>Notes</th><th>Review</th></tr></thead><tbody>{prospect_rows}</tbody></table>
    <h2>Recent activity</h2><ul>{log_rows}</ul>
    </body></html>""")



@app.get("/share-kit", response_class=HTMLResponse)
def manual_share_kit():
    """Prepare a compliant sharing pack for a post supplied manually by the owner."""
    with db() as conn:
        posts = conn.execute("SELECT * FROM manual_posts ORDER BY id DESC LIMIT 20").fetchall()
        products = conn.execute("SELECT product_id,name FROM products ORDER BY name").fetchall()
    esc = lambda value: html.escape(str(value or ""), quote=True)
    rows = "".join(
        f"<tr><td>{p['id']}</td><td>{esc(p['caption'][:160])}</td>"
        f"<td><a href='/share-kit/{p['id']}'>Open sharing links</a></td>"
        f"<td>{esc(p['created_at'])}</td></tr>" for p in posts
    ) or "<tr><td colspan='4'>No manual posts prepared yet.</td></tr>"
    return HTMLResponse(f"""<!doctype html><html><head><meta charset='utf-8'>
    <meta name='viewport' content='width=device-width,initial-scale=1'><title>Manual post sharing</title>
    <style>body{{font:15px Arial,sans-serif;max-width:900px;margin:30px auto;padding:0 16px;color:#17202a}}
    textarea,input{{width:100%;box-sizing:border-box;padding:11px;margin:7px 0 14px;border:1px solid #ccd2d8;border-radius:7px}}
    textarea{{min-height:150px}}button,a{{display:inline-block;padding:10px 14px;border-radius:6px;margin:6px 6px 6px 0}}
    button{{background:#176b45;color:white;border:0;cursor:pointer}}a{{background:#eee;color:#17202a;text-decoration:none}}
    table{{width:100%;border-collapse:collapse}}td,th{{padding:9px;border-bottom:1px solid #ddd;text-align:left}}</style>
    </head><body><a href='/'>← Dashboard</a><h1>Manual post sharing kit</h1>
    <p>Paste your own post. The agent prepares official share links and relevant group/Page search links.
    Facebook will ask you to choose where to share; this tool does not auto-post or bypass group rules.</p>
    <form method='post' action='/share-kit/create'>
    <label>Post caption</label><textarea name='caption' required maxlength='5000' placeholder='Paste your complete post here'></textarea>
    <label>Public post/product URL (optional)</label><input name='post_url' type='url' maxlength='1000' placeholder='https://...'>
    <label>Related Cart2Door product (optional; needed for Content Studio draft)</label>
    <select name='product_id'><option value=''>No product selected</option>
    {''.join(f"<option value='{esc(p['product_id'])}'>{esc(p['name'])}</option>" for p in products)}</select>
    <button type='submit'>Prepare sharing links</button></form>
    <h2>Recent sharing packs</h2><table><thead><tr><th>ID</th><th>Caption</th><th>Links</th><th>Created</th></tr></thead><tbody>{rows}</tbody></table>
    </body></html>""")


@app.post("/share-kit/create")
def create_manual_share_pack(caption: str = Form(...), post_url: str = Form(""), product_id: str = Form("")):
    caption = caption.strip()
    post_url = post_url.strip()
    if not caption or len(caption) > 5000:
        raise HTTPException(status_code=400, detail="Caption must be between 1 and 5000 characters.")
    if post_url:
        parsed = urllib.parse.urlsplit(post_url)
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
            raise HTTPException(status_code=400, detail="Post URL must be a public HTTPS URL.")
    with db() as conn:
        if product_id and not conn.execute("SELECT 1 FROM products WHERE product_id=?", (product_id,)).fetchone():
            raise HTTPException(status_code=400, detail="Selected Cart2Door product was not found. Sync products first.")
        cursor = conn.execute(
            "INSERT INTO manual_posts(caption,post_url,product_id,created_at) VALUES(?,?,?,?) RETURNING id",
            (caption, post_url, product_id, datetime.now(timezone.utc).isoformat()),
        )
        post_id = cursor.fetchone()["id"]
    log("manual_share_pack_created", f"Prepared manual post sharing pack #{post_id}.")
    return RedirectResponse(f"/share-kit/{post_id}", status_code=303)


@app.get("/share-kit/{post_id}", response_class=HTMLResponse)
def manual_share_pack(post_id: int):
    with db() as conn:
        post = conn.execute("SELECT * FROM manual_posts WHERE id=?", (post_id,)).fetchone()
        destinations = conn.execute(
            "SELECT name,url,kind,score FROM prospects WHERE status IN ('review','approved') ORDER BY score DESC,id DESC LIMIT 12"
        ).fetchall()
    if post is None:
        raise HTTPException(status_code=404, detail="Sharing pack not found.")
    with db() as conn:
        product = conn.execute("SELECT product_id FROM products WHERE product_id=?", (post["product_id"],)).fetchone() if post["product_id"] else None
    esc = lambda value: html.escape(str(value or ""), quote=True)
    search_text = post["caption"][:180]
    group_query = urllib.parse.quote(search_text + " Pakistan Facebook groups")
    page_query = urllib.parse.quote(search_text + " Pakistan Facebook pages")
    fb_share = "https://www.facebook.com/sharer/sharer.php?" + urllib.parse.urlencode({"u": post["post_url"]}) if post["post_url"] else "https://www.facebook.com/"
    wa_share = "https://wa.me/?text=" + urllib.parse.quote(post["caption"] + (("\\n" + post["post_url"]) if post["post_url"] else ""))
    share_caption = post["caption"].strip()
    if post["post_url"] and post["post_url"] not in share_caption:
        share_caption = f"{share_caption}\n\n{post['post_url']}"
    destinations_html = "".join(
        f"<tr><td>{esc(item['name'])}</td><td>{esc(item['kind'])}</td><td>{item['score']}/100</td>"
        f"<td><button type='button' class='destination-share' data-url='{esc(item['url'])}' "
        f"data-caption='{esc(share_caption)}' onclick='openDestinationAndCopy(this)'>Open + copy post</button></td></tr>"
        for item in destinations
    ) or "<tr><td colspan='4'>No researched destinations yet. Run public research from the dashboard first.</td></tr>"
    if product:
        facebook_studio = build_dashboard_handoff_url(product["product_id"], post["caption"], "facebook")
        instagram_studio = build_dashboard_handoff_url(product["product_id"], post["caption"], "instagram")
        studio_links = (
            f"<p><a href='{esc(facebook_studio)}' target='_blank' rel='noopener'>Create Facebook draft in Cart2Door</a>"
            f"<a href='{esc(instagram_studio)}' target='_blank' rel='noopener'>Create Instagram draft in Cart2Door</a></p>"
            "<small>Opens your authenticated Content Studio with this caption and a catalog product selected. Review and submit the draft there; this agent does not publish it.</small>"
        )
    else:
        studio_links = "<p>Sync Cart2Door products first to prepare a Facebook/Instagram Content Studio draft.</p>"
    return HTMLResponse(f"""<!doctype html><html><head><meta charset='utf-8'>
    <meta name='viewport' content='width=device-width,initial-scale=1'><title>Sharing pack #{post_id}</title>
    <style>body{{font:15px Arial,sans-serif;max-width:850px;margin:30px auto;padding:0 16px;color:#17202a}}
    textarea{{width:100%;min-height:160px;padding:12px;box-sizing:border-box}}a,button{{display:inline-block;padding:10px 13px;margin:6px;background:#eee;color:#17202a;text-decoration:none;border:0;border-radius:6px;cursor:pointer}}
    .destination-share{{background:#176b45;color:#fff}}
    </style><script>
    async function openDestinationAndCopy(button){{
      const url=button.dataset.url, caption=button.dataset.caption;
      window.open(url,'_blank','noopener');
      try{{await navigator.clipboard.writeText(caption);button.textContent='Opened + caption copied';}}
      catch(error){{const box=document.getElementById('share-caption');box.focus();box.select();button.textContent='Opened — copy selected caption';}}
    }}
    </script></head><body><a href='/share-kit'>← Sharing kit</a><h1>Sharing pack #{post_id}</h1>
    <p>Har target ke liye button dabao: destination alag tab mein khulega aur post caption copy ho jayega. Wahan composer mein paste karke Post dabao.</p>
    <textarea id='share-caption' readonly>{esc(share_caption)}</textarea>
    <button type='button' onclick="navigator.clipboard.writeText(document.getElementById('share-caption').value)">Copy post caption</button>
    <p><a href='{esc(fb_share)}' target='_blank' rel='noopener'>Share on Facebook</a>
    <a href='{esc(wa_share)}' target='_blank' rel='noopener'>Share on WhatsApp</a></p>
    <h2>Publish to your own connected accounts</h2>{studio_links}
    <h2>Relevant researched destinations</h2>
    <p><a href='https://www.facebook.com/search/groups/?q={group_query}' target='_blank' rel='noopener'>Search Facebook groups</a>
    <a href='https://www.facebook.com/search/pages/?q={page_query}' target='_blank' rel='noopener'>Search Facebook Pages</a>
    <a href='https://www.instagram.com/' target='_blank' rel='noopener'>Open Instagram</a></p>
    <table><thead><tr><th>Destination</th><th>Type</th><th>Fit</th><th>Action</th></tr></thead><tbody>{destinations_html}</tbody></table>
    <p>Each target button opens that exact public Group/Page/profile and copies your complete caption (including the supplied post URL). Paste it into the destination composer and press Post yourself. Facebook does not provide a supported URL that pre-fills arbitrary Group/Page composers; some destinations may disable visitor posts or require membership. The agent never auto-posts.</p>
    </body></html>""")

@app.post("/prospects")
def add_prospect(
    name: str = Form(...), url: str = Form(...),
    kind: Literal["group", "page", "creator", "community"] = Form(...),
    notes: str = Form(""),
):
    url = url.strip()
    if len(name.strip()) < 2 or len(url) > 500:
        raise HTTPException(status_code=400, detail="Enter a valid name and URL.")
    if not is_allowed_social_url(url):
        raise HTTPException(
            status_code=400,
            detail="Use a public HTTPS Facebook or Instagram URL only.",
        )
    score = score_prospect(name, notes, kind)
    with db() as conn:
        conn.execute(
            "INSERT INTO prospects(name,url,kind,notes,score,status,created_at) VALUES(?,?,?,?,?,'research',?)",
            (name.strip()[:180], url.strip()[:500], kind, notes.strip()[:1000], score,
             datetime.now(timezone.utc).isoformat()),
        )
    log("prospect_added", f"{kind}: {name.strip()} (fit score {score})")
    return RedirectResponse("/", status_code=303)


@app.post("/prospects/{prospect_id}/status")
def update_status(
    prospect_id: int,
    status: Literal["research", "review", "approved", "dismissed"] = Form(...),
):
    with db() as conn:
        row = conn.execute("SELECT name FROM prospects WHERE id=?", (prospect_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Target not found.")
        conn.execute("UPDATE prospects SET status=? WHERE id=?", (status, prospect_id))
    log("status_changed", f"{row['name']}: {status}")
    return RedirectResponse("/", status_code=303)
