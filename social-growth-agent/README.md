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
- Runs daily at 09:00 Pakistan time through Vercel Cron in production to sync products and prepare Facebook + Instagram caption handoffs.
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

Open http://127.0.0.1:8001, click **Test live API connection**, then **Sync products from Cart2Door**. Click **Find public groups & Pages automatically** to search indexed public web results for product-related destinations and add them to the review queue. In production, Vercel Cron syncs products and creates prefilled Facebook/Instagram Content Studio handoffs daily at 09:00 Pakistan time. Locally, click **Run automation now**. Each caption page opens the existing authenticated Cart2Door Content Studio with product, platform, and caption prefilled. Sign in, review, add media if needed, and save through the existing Content API. It remains a draft until approved/published in Cart2Door; this agent never receives or stores Meta tokens. Set `WHATSAPP_NUMBER` in `.env` using country-code digits only (e.g. `923...`).

## Configuration and security
Copy `.env.example` to `.env`. The default read-only catalog URL points to the Cart2Door production API. Local development does not require a password. Production deployments use HTTP Basic Authentication and must keep the database URI and generated agent password private. Never commit real tokens or passwords.

## Publishing handoff
The agent does not implement a second Meta OAuth flow. It hands reviewed captions to Cart2Door's existing authenticated Content Studio. The existing dashboard/backend remain responsible for authentication, draft creation, media upload, approval, scheduling, and official Meta publishing. This avoids duplicate token storage. The handoff only pre-fills the dashboard; it does not upload media or publish automatically. For a manually supplied post, use **Manual Post Sharing Kit**, optionally select its related Cart2Door product, and open a prefilled Facebook/Instagram draft in the existing authenticated Content Studio. The kit also lists researched Groups/Pages so you can open each destination and share only where its rules allow.

## Free cloud deployment (Vercel + existing MongoDB)

The agent can run as a separate Vercel project using Vercel's Python/FastAPI runtime. It is serverless: there is no always-running Python process. Agent state is persisted in the existing Cart2Door MongoDB database using a dedicated GridFS bucket and state collection; existing Cart2Door collections are not modified.

### One-time setup

1. In Vercel, create a **separate project** from this same GitHub repository. Set **Root Directory** to `social-growth-agent` and keep the framework/runtime auto-detected as FastAPI/Python.
2. Add these Environment Variables for Production (and Preview only if needed):
   - `MONGODB_URI`: the same MongoDB connection URI already used by Cart2Door's backend. Never paste it into source code, GitHub files, or chat.
   - `MONGODB_DATABASE`: `test` (the existing Cart2Door database).
   - `AGENT_USERNAME`: `cart2door-admin`.
   - `AGENT_PASSWORD`: create a strong, unique password.
   - `CRON_SECRET`: create a separate long random secret for scheduled calls.
   - `CART2DOOR_STORE_URL`: `https://trend-gadgets-storefront.vercel.app`.
   - `WHATSAPP_NUMBER`: WhatsApp number in country-code digits only (optional).
3. Deploy the project. Open the assigned Vercel URL; the dashboard uses HTTP Basic Authentication.
4. In the Cart2Door frontend Vercel project, set `NEXT_PUBLIC_SOCIAL_GROWTH_AGENT_URL` to this new agent URL only if you want the existing dashboard shortcut to open the hosted agent. Redeploy the frontend after changing it.

### Daily automation

The included Vercel Cron calls `/cron/daily` at 04:00 UTC (09:00 Pakistan time). Vercel supplies the `CRON_SECRET` as a Bearer token. The route verifies it before syncing products and preparing one Facebook + Instagram handoff per product/day. The cron is configured once daily to fit Vercel Hobby scheduling limits. Your PC does not need to be on.

### Important limits

Vercel Functions are request-driven and do not keep an always-on scheduler process alive. The previous in-process APScheduler was removed for this deployment. Dashboard requests and cron executions must finish within the plan's function duration limits; very large public research runs may need to be split into smaller batches. Vercel Cron does not guarantee an always-running worker and failed invocations may need to be retried by a later run or manually from the dashboard.

All dashboard routes are protected by HTTP Basic Authentication when hosted on Vercel. Keep `MONGODB_URI`, `AGENT_PASSWORD`, and `CRON_SECRET` private. The public `/health` endpoint exposes only service health and synced product count.
