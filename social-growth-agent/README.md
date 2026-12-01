# Cart2Door Social Growth Agent

A separate, opt-in growth workspace for Cart2Door. This folder does not modify the existing storefront, backend, scheduler, or Meta publishing code.

## What this MVP does
- Scores audience/group/page opportunities from research notes and public URLs using configurable keywords.
- Keeps a local SQLite prospect/research log.
- Builds a review queue for promotional content.
- Requires an explicit human approval step before any publishing integration is enabled.
- Provides an audit log and conservative rate-limit settings.

## What it deliberately does not do
- No automated friend requests, unsolicited follows, scraping of private profiles, CAPTCHA bypass, or mass/group spam.
- It does not pretend that a browser click is an officially supported Meta action.
- Group/Page sharing and account actions are only possible where Meta explicitly permits them and the account has the required permissions. The initial version records and prepares opportunities; it does not publish to groups or send requests.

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
uvicorn app:app --reload
```

Open http://127.0.0.1:8000

## Configuration
Copy `.env.example` to `.env`. No Meta token is required for the research-only MVP. Never commit real access tokens or passwords.

## Next integration steps
1. Define the Cart2Door audience keywords and Pakistan-focused categories.
2. Connect Meta through the official OAuth flow and request only permissions approved for the app.
3. Add official Page publishing for assets/accounts that have the necessary access.
4. Keep group sharing, follows, and invitations as manual/approved tasks wherever Meta does not expose a permitted API.

## Deployment
This is a separate Python service and should run on a persistent Python host if scheduled background work is added. GitHub Pages and static hosting cannot run this backend. Do not put Meta secrets in frontend code or GitHub source.
