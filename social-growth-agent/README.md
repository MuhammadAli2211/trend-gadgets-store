# Cart2Door Social Growth Agent

A separate, opt-in growth workspace for Cart2Door. This folder does not modify the existing storefront, backend, scheduler, or Meta publishing code. It reads active product details from Cart2Door's existing public catalog API.

## What this version does
- Syncs active Cart2Door products (name, price, category, tags, description) from the existing public catalog API; no admin password is needed.
- Creates product-based audience hypotheses and search keywords.
- Generates copy-ready Facebook and Instagram captions with product name, price, description, WhatsApp link (when configured), and one product link.
- Generates Facebook/web search links from product names, categories, and tags, including Pakistan-focused search phrases.
- Automatically queries public Bing RSS search results for product-related Facebook Groups, Facebook Pages and Instagram profiles, classifies destination URLs, deduplicates them, assigns a heuristic fit score, and saves candidates in a review queue. Search results are unverified and must be reviewed.
- Scores manually added public group/Page opportunities using product relevance, Pakistan/local-shopping signals, and basic spam-signal penalties. Scores are heuristic, not verified audience metrics.
- Stores the agent's SQLite-backed prospect/research log and review queue persistently in the existing MongoDB cluster using a dedicated GridFS bucket (it does not modify Cart2Door's existing collections). Local development can still use SQLite.
- Runs daily at 09:00 Pakistan time (configurable) to sync products and prepare Facebook + Instagram caption handoffs.
- Creates a deduplicated queue so each product/platform pair is prepared once per day.
- Includes a **Run automation now** control and manual post sharing kit.
- Provides a local audit log for sync and review actions.

## Browser companion (Chrome / Edge)
A lightweight extension is in `browser-companion/`. It adds quick buttons to open the local agent dashboard, manual sharing kit, Facebook, and Instagram in your normal browser.
Install steps: open `chrome://extensions` (or `edge://extensions`), enable Developer mode, click **Load unpacked**, and choose the `social-growth-agent/browser-companion` folder. Run the agent first at `http://127.0.0.1:8001`.
**This first companion is a quick-launch helper only**; it does not remotely click/type in Facebook or Instagram. It never reads cookies, passwords, or tokens.

## Deliberate limits
- No automated friend requests, unsolicited follows, private-profile scraping, CAPTCHA bypass, mass/group spam, or auto-publishing to groups/other Pages.
- It does not pretend that browser clicks are an officially supported Meta action.
- Public search prospects are unverified; manually check destination relevance, activity, and rules.
- Publishing to your own authorized Facebook Page/Instagram remains in Cart2Door's existing authenticated backend and publishing workflow.

## Run locally (Python 3.10+)
```bash
cd social-growth-agent
python -m venv .venv
# Windows:
.venv\\Scripts\\activate
# macOS/Linux:
# source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env
uvicorn app:app --host 127.0.0.1 --port 8001
```

Open http://127.0.0.1:8001, click **Test live API connection**, then **Sync products from Cart2Door**. Click **Find public groups & Pages automatically** to search indexed public web results for product-related destinations and add them to the review queue. The daily job syncs products and creates prefilled Facebook/Instagram Content Studio handoffs. You can also click **Run automation now**. Each caption page opens the existing authenticated Cart2Door Content Studio with product, platform, and caption prefilled. Sign in, review, add media if needed, and save through the existing Content API. It remains a draft until approved/published in Cart2Door; this agent never receives or stores Meta tokens. Set `WHATSAPP_NUMBER` in `.env` using country-code digits only (e.g. `923...`).

## Configuration and security
Copy `.env.example` to `.env`. The default read-only catalog URL points to the Cart2Door production API. Local development does not require a password. Production deployments use HTTP Basic Authentication and must keep the database URI and generated agent password private. Never commit real tokens or passwords.

## Publishing handoff
The agent does not implement a second Meta OAuth flow. It hands reviewed captions to Cart2Door's existing authenticated Content Studio. The existing dashboard/backend remain responsible for authentication, draft creation, media upload, approval, scheduling, and official Meta publishing. This avoids duplicate token storage. The handoff only pre-fills the dashboard; it does not upload media or publish automatically. For a manually supplied post, use **Manual Post Sharing Kit**, optionally select its related Cart2Door product, and open a prefilled Facebook/Instagram draft in the existing authenticated Content Studio. The kit also lists researched Groups/Pages so you can open each destination and share only where its rules allow.

## Free cloud deployment (Render + existing MongoDB + GitHub Actions)

The free Render service uses the existing Cart2Door MongoDB cluster for persistent agent data. It stores a dedicated database snapshot in a separate GridFS bucket inside the configured MongoDB database; existing Cart2Door collections are not modified. Render's free web service sleeps after inactivity, so the first visit can take time to wake. Free-tier limits can change.

### One-time setup

1. In Render, choose **New → Blueprint**, connect this GitHub repository, and deploy the `render.yaml` Blueprint.
2. In the Render service's Environment settings, set `MONGODB_URI` to the same MongoDB connection URI already used by Cart2Door's backend. Set `MONGODB_DATABASE` to the existing Cart2Door database name (currently documented in the project as `test`). Do not paste the URI into GitHub, issues, or chat.
3. In GitHub, open **Settings → Secrets and variables → Actions → New repository secret**. Add `SOCIAL_GROWTH_MONGODB_URI` with the same MongoDB URI. This lets the scheduled daily workflow use the same persistent MongoDB storage.
4. Keep Render's generated `AGENT_PASSWORD`; the dashboard username is `cart2door-admin`. Retrieve the generated password from Render's Environment page.
5. After the Render service is live, open its `https://<service-name>.onrender.com` address. If Render assigned a different name, set `NEXT_PUBLIC_SOCIAL_GROWTH_AGENT_URL` in the Vercel frontend environment and redeploy.

### Daily automation

GitHub Actions runs product sync and prepares daily Facebook + Instagram handoffs at 09:00 Pakistan time (04:00 UTC). It uses the `SOCIAL_GROWTH_MONGODB_URI` secret to write to the same MongoDB-backed agent storage. Your PC does not need to be on.

All dashboard/action routes remain protected by HTTP Basic Authentication. `/health` is public only for the hosting provider's health check. Never publish the database URI or agent password in source code, screenshots, or chat.
