# Chrome Browser Companion

This is a lightweight Chrome/Edge Manifest V3 companion for the Cart2Door Social Growth Agent.

## Install (unpacked)
1. Run the Python agent locally: `cd social-growth-agent && uvicorn app:app --host 127.0.0.1 --port 8000`.
2. Open Chrome/Edge extensions page (`chrome://extensions` or `edge://extensions`).
3. Enable **Developer mode**.
4. Choose **Load unpacked** and select this `browser-companion` folder.
5. Click the extension icon. Use the shortcuts to open the local agent, share kit, Facebook, or Instagram.
6. Log in normally to Facebook/Instagram in your browser if needed.

## Safety / scope
- The companion does not inspect page content, access cookies/passwords, store login sessions, send friend/follow requests, bypass CAPTCHA, or auto-publish to groups/other Pages.
- It opens normal browser tabs so the user can use their existing signed-in session.
- Actual posting/sharing remains a deliberate user action, subject to Meta's UI, permissions, rate limits, and destination rules.
- The local agent dashboard currently has no authentication. Keep it bound to localhost; do not expose port 8000 publicly.
- This first version is a quick-launch companion, not a remote-control bridge. It does not let the Python service click or type into social websites.
