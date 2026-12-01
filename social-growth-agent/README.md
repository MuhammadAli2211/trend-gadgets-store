# Cart2Door Social Growth Agent

A separate, opt-in growth workspace for Cart2Door. This folder does not modify the existing storefront, backend, scheduler, or Meta publishing code. It reads active product details from Cart2Door's existing public catalog API.

## What this MVP does
- Syncs active Cart2Door products (name, price, category, tags, description) from the existing public catalog API; no admin password is needed.
- Creates product-based audience hypotheses and search keywords.
- Generates copy-ready Facebook and Instagram captions with product name, price, description, WhatsApp contact link, and the single product link.
- Generates Facebook and web search links from product names, categories, and tags, including Pakistan-focused search phrases.
- Scores manually added public group/Page opportunities using product relevance, Pakistan/local-shopping signals, and basic spam-signal penalties. Scores are heuristic, not verified audience metrics.
- Accepts only HTTPS Facebook/Instagram prospect links (rejects unrelated domains, local addresses, credentials, and unusual ports).
- Keeps a local SQLite prospect/research log.
- Keeps a review queue for public group/Page prospects.
- Requires an explicit human approval step before any publishing integration is enabled.
- Provides a local audit log for sync and review actions.

## What it deliberately does not do
- No automated friend requests, unsolicited follows, scraping of private profiles, CAPTCHA bypass, or mass/group spam.
- It does not pretend that a browser click is an officially supported Meta action.
- Group/Page sharing and account actions are only possible where Meta explicitly permits them and the account has the required permissions. The initial version generates search suggestions and records reviewed opportunities; it does not automatically discover, join, publish to groups, or send requests.

## Run locally (Python 3.10+)
```bash
cd social-growth-agent
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
# source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env
uvicorn app:app --reload
```

Open http://127.0.0.1:8000, click **Test live API connection** first, then **Sync products from Cart2Door**. The diagnostic is read-only and reports API reachability, returned product count, and sample response fields. After syncing, use **Create post** beside any product to prepare Facebook/Instagram captions. Each caption page also has a **Continue in Cart2Door Content Studio** link that opens the existing authenticated dashboard with product, platform, and caption prefilled. Sign in to Cart2Door, review the draft, add media if needed, and save it through the existing Content API. It remains a draft until you approve/publish it in Cart2Door; this agent never receives or stores Meta tokens. Set `WHATSAPP_NUMBER` in `.env` using country code digits only (for example, `923...`) to include the direct WhatsApp link. The GitHub Actions workflow also runs syntax, import, and scoring unit tests.

## Configuration
Copy `.env.example` to `.env`. The default read-only catalog URL points to the Cart2Door production API. No admin password or Meta token is required for the research-only MVP. **Keep this service bound to localhost for personal use.** The current dashboard does not include user authentication; do not expose it directly to the public internet. If hosted remotely, put it behind a trusted authentication layer and HTTPS. Never commit real access tokens or passwords.

## Publishing handoff
The agent does not implement a second Meta OAuth flow. It hands reviewed captions to Cart2Door's existing authenticated Content Studio using a prefilled URL. The existing dashboard and backend remain responsible for authentication, draft creation, media upload, approval, scheduling, and official Meta publishing. This keeps Page tokens in the Cart2Door backend and avoids duplicate token storage. The dashboard handoff only creates a draft; it does not publish automatically.

## Deployment
This is a separate Python service and should run on a persistent Python host if scheduled background work is added. GitHub Pages and static hosting cannot run this backend. Do not put Meta secrets in frontend code or GitHub source.
