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

Open http://127.0.0.1:8000, click **Test live API connection** first, then **Sync products from Cart2Door**. The diagnostic is read-only and reports API reachability, returned product count, and sample response fields. After syncing, use **Create post** beside any product to prepare copy-ready Facebook/Instagram captions. Set `WHATSAPP_NUMBER` in `.env` using country code digits only (for example, `923...`) to include the direct WhatsApp link. Drafts are not published automatically. The GitHub Actions workflow also runs syntax, import, and scoring unit tests.

## Configuration
Copy `.env.example` to `.env`. The default read-only catalog URL points to the Cart2Door production API. No admin password or Meta token is required for the research-only MVP. **Keep this service bound to localhost for personal use.** The current dashboard does not include user authentication; do not expose it directly to the public internet. If hosted remotely, put it behind a trusted authentication layer and HTTPS. Never commit real access tokens or passwords.

## Next integration steps
1. Define the Cart2Door audience keywords and Pakistan-focused categories.
2. Connect Meta through the official OAuth flow and request only permissions approved for the app.
3. Add official Page publishing for assets/accounts that have the necessary access.
4. Keep group sharing, follows, and invitations as manual/approved tasks wherever Meta does not expose a permitted API.

## Deployment
This is a separate Python service and should run on a persistent Python host if scheduled background work is added. GitHub Pages and static hosting cannot run this backend. Do not put Meta secrets in frontend code or GitHub source.
