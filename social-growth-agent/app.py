from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from fastapi import FastAPI, Form, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse

load_dotenv()

APP_NAME = os.getenv("APP_NAME", "Cart2Door Social Growth Agent")
DB_PATH = Path(os.getenv("DATABASE_PATH", "./data/social_growth.db"))
DB_PATH.parent.mkdir(parents=True, exist_ok=True)

app = FastAPI(title=APP_NAME, version="0.1.0")

DEFAULT_KEYWORDS = [
    "gadgets", "electronics", "mobile accessories", "online shopping",
    "tech deals", "home gadgets", " pakistan", "karachi", "lahore",
]


@contextmanager
def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS prospects (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                url TEXT NOT NULL,
                kind TEXT NOT NULL CHECK(kind IN ('group','page','creator','community')),
                notes TEXT DEFAULT '',
                score INTEGER NOT NULL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'research'
                    CHECK(status IN ('research','review','approved','dismissed')),
                created_at TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS audit_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                action TEXT NOT NULL,
                details TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)


def score_prospect(name: str, notes: str, kind: str) -> int:
    text = f"{name} {notes}".lower()
    keywords = [word.strip() for word in DEFAULT_KEYWORDS if word.strip()]
    score = sum(1 for word in keywords if word in text) * 12
    if kind in {"group", "community"} and any(
        word in text for word in ("buy", "sell", "deals", "shopping", "market")
    ):
        score += 15
    if "pakistan" in text or "karachi" in text or "lahore" in text:
        score += 15
    return min(score, 100)


def log(action: str, details: str) -> None:
    with db() as conn:
        conn.execute(
            "INSERT INTO audit_log(action, details, created_at) VALUES (?, ?, ?)",
            (action, details, datetime.now(timezone.utc).isoformat()),
        )


@app.on_event("startup")
def startup() -> None:
    init_db()


@app.get("/health")
def health():
    return {"status": "ok", "app": APP_NAME, "mode": "research-and-review-only"}


@app.get("/", response_class=HTMLResponse)
def dashboard():
    with db() as conn:
        prospects = conn.execute(
            "SELECT * FROM prospects ORDER BY score DESC, id DESC"
        ).fetchall()
        logs = conn.execute(
            "SELECT * FROM audit_log ORDER BY id DESC LIMIT 8"
        ).fetchall()

    rows = "".join(
        f"<tr><td>{p['name']}</td><td>{p['kind']}</td>"
        f"<td><a href='{p['url']}' target='_blank' rel='noopener'>Open</a></td>"
        f"<td>{p['score']}/100</td><td>{p['status']}</td>"
        f"<td>{p['notes']}</td><td>"
        f"<form method='post' action='/prospects/{p['id']}/status'>"
        "<select name='status'><option>research</option><option>review</option>"
        "<option>approved</option><option>dismissed</option></select>"
        "<button>Save</button></form></td></tr>"
        for p in prospects
    ) or "<tr><td colspan='7'>No research targets yet.</td></tr>"

    log_rows = "".join(
        f"<li><b>{item['action']}</b> — {item['details']} "
        f"<small>{item['created_at']}</small></li>" for item in logs
    ) or "<li>No activity yet.</li>"

    return HTMLResponse(f"""
    <!doctype html><html><head><meta charset='utf-8'>
    <meta name='viewport' content='width=device-width, initial-scale=1'>
    <title>{APP_NAME}</title>
    <style>
    body{{font:15px Arial,sans-serif;max-width:1100px;margin:32px auto;padding:0 16px;color:#17202a}}
    h1{{margin-bottom:4px}} .muted{{color:#667085}} form.add{{display:grid;grid-template-columns:1fr 1fr 140px 2fr auto;gap:8px;margin:20px 0}}
    input,select,button{{padding:10px;border:1px solid #ccd2d8;border-radius:6px}}
    button{{cursor:pointer;background:#176b45;color:white;border:0}}
    table{{border-collapse:collapse;width:100%;font-size:14px}} th,td{{padding:10px;border-bottom:1px solid #e5e7eb;text-align:left}}
    .notice{{background:#fff7e6;padding:12px;border-radius:8px;margin:18px 0}}
    @media(max-width:700px){{form.add{{grid-template-columns:1fr}} table{{display:block;overflow-x:auto}}}}
    </style></head><body>
    <h1>{APP_NAME}</h1><p class='muted'>Separate research workspace · v0.1.0</p>
    <div class='notice'><b>Safe mode:</b> This version researches and scores prospects only.
    It does not send friend requests, mass follows, scrape private profiles, or auto-post to groups.
    Use only Meta-approved publishing actions and respect each community's rules.</div>
    <h2>Add a research target</h2>
    <form class='add' method='post' action='/prospects'>
      <input name='name' placeholder='Group/Page name' required>
      <input name='url' type='url' placeholder='Public URL' required>
      <select name='kind'><option value='group'>Group</option><option value='page'>Page</option>
      <option value='creator'>Creator</option><option value='community'>Community</option></select>
      <input name='notes' placeholder='Topics, location, activity, rules...'>
      <button type='submit'>Add & score</button>
    </form>
    <h2>Research targets</h2>
    <table><thead><tr><th>Name</th><th>Type</th><th>Link</th><th>Fit</th>
    <th>Status</th><th>Notes</th><th>Review</th></tr></thead><tbody>{rows}</tbody></table>
    <h2>Recent activity</h2><ul>{log_rows}</ul>
    </body></html>
    """)


@app.post("/prospects")
def add_prospect(
    name: str = Form(...),
    url: str = Form(...),
    kind: Literal["group", "page", "creator", "community"] = Form(...),
    notes: str = Form(""),
):
    if not url.startswith(("https://", "http://")):
        raise HTTPException(status_code=400, detail="A valid public URL is required.")
    score = score_prospect(name, notes, kind)
    with db() as conn:
        conn.execute(
            """INSERT INTO prospects(name,url,kind,notes,score,status,created_at)
               VALUES(?,?,?,?,?,'research',?)""",
            (name.strip(), url.strip(), kind, notes.strip(), score,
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
