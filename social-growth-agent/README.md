# Cart2Door Social Growth Agent

A separate, opt-in growth workspace for Cart2Door. This folder does not modify the existing storefront, backend, scheduler, or Meta publishing code. It reads active product details from Cart2Door's existing public catalog API.

## What this version does
- Syncs active Cart2Door products (name, price, category, tags, description) from the existing public catalog API; no admin password is needed.
- Creates product-based audience hypotheses and search keywords.
- Generates copy-ready Facebook and Instagram captions with product name, price, description, WhatsApp contact link, and the single product link.
- Generates Facebook and web search links from product names, categories, and tags, including Pakistan-focused search phrases.
- Automatically queries public Bing RSS search results for product-related Facebook groups/Pages, filters to Facebook URLs, deduplicates them, assigns a heuristic fit score, and saves candidates in a review queue. Search results are unverified and must be reviewed.
- Scores manually added public group/Page opportunities using product relevance, Pakistan/local-shopping signals, and basic spam-signal penalties. Scores are heuristic, not verified audience metrics.
- Accepts only HTTPS Facebook/Instagram prospect links (rejects unrelated domains, local addresses, credentials, and unusual ports).
- Keeps a local SQLite prospect/research log.
- Keeps a review queue for public group/Page prospects.
- Runs daily at 09:00 Pakistan time (configurable) to sync products and prepare Facebook + Instagram caption handoffs.\n- Creates a deduplicated review queue so each product/platform pair is prepared once per day.\n- Includes a **Run automation now** control.
- Includes a manual post sharing kit: paste a post once, save it, and get Facebook/WhatsApp share links plus relevant group/Page search links.
- Requires an explicit human approval step before any publishing integration is enabled.
- Provides a local audit log for sync and review actions.

## What it deliberately does not do
- No automated friend requests, unsolicited follows, scraping of private profiles, CAPTCHA bypass, or mass/group spam.
- It does not pretend that a browser click is an officially supported Meta action.
- Group/Page sharing and account actions are only possible where Meta explicitly permits them and the account has the required permissions. The agent can prepare a sharing pack for any post supplied manually, with Facebook/WhatsApp share links and group/Page search links. It does not automatically discover, join, publish to groups, publish to unrelated Pages, or send requests.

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

Open http://127.0.0.1:8000, click **Test live API connection** first, then **Sync products from Cart2Door**. Click **Find public groups & Pages automatically** to search indexed public web results for product-related destinations and add them to the review queue. The diagnostic is read-only and reports API reachability, returned product count, and sample response fields. After startup, the daily job syncs products and creates a queue of prefilled Facebook/Instagram Content Studio handoffs. You can also click **Run automation now**. Each caption page also has a **Continue in Cart2Door Content Studio** link that opens the existing authenticated dashboard with product, platform, and caption prefilled. Sign in to Cart2Door, review the draft, add media if needed, and save it through the existing Content API. It remains a draft until you approve/publish it in Cart2Door; this agent never receives or stores Meta tokens. Set `WHATSAPP_NUMBER` in `.env` using country code digits only (for example, `923...`) to include the direct WhatsApp link. The GitHub Actions workflow also runs syntax, import, and scoring unit tests.

## Configuration
Copy `.env.example` to `.env`. The default read-only catalog URL points to the Cart2Door production API. No admin password or Meta token is required for the research-only MVP. **Keep this service bound to localhost for personal use.** The current dashboard does not include user authentication; do not expose it directly to the public internet. If hosted remotely, put it behind a trusted authentication layer and HTTPS. Never commit real access tokens or passwords.

## Publishing handoff
The agent does not implement a second Meta OAuth flow. It hands reviewed captions to Cart2Door's existing authenticated Content Studio using a prefilled URL. The existing dashboard and backend remain responsible for authentication, draft creation, media upload, approval, scheduling, and official Meta publishing. This keeps Page tokens in the Cart2Door backend and avoids duplicate token storage. The handoff opens Content Studio with product and caption prefilled; it does not upload media or create/publish a draft by itself. For a post you provide manually, use the **Manual Post Sharing Kit** from the dashboard to create a saved sharing pack. You must sign in and complete the existing Cart2Door media, review, save, approval and publishing process.

## Deployment
This is a separate Python service and must run continuously on a persistent Python host for daily scheduling. If the process is stopped, the job will not run. Configure `AUTOMATION_HOUR_PK` and `AUTOMATION_MINUTE_PK` to change the Pakistan-time schedule. GitHub Pages and static hosting cannot run this backend. Do not put Meta secrets in frontend code or GitHub source.
