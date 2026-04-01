---
name: browser-auth
description: "Authenticate to Microsoft 365 services (Outlook, Teams, etc.) via browser-use with a real Chrome profile. Use this skill whenever you need to open an authenticated Microsoft web app. This is the foundation for outlook-calendar, teams-chat, and other browser-based skills. Trigger when: opening Outlook, Teams, or any M365 service that requires login."
---

# Browser Auth — Authenticated Browser Session for M365

This skill launches a Chrome browser with the user's real profile (preserving cookies/sessions) and handles the Microsoft account picker if it appears.

## Why a real Chrome profile?

Headless Chromium and fresh browser instances lack saved cookies, so M365 pages get stuck on loading screens. Using `--headed --profile "Default"` gives access to the user's existing login sessions.

## Launch

```bash
browser-use --headed --profile "Default" open <url>
```

- Always use `--headed` — Outlook and Teams rely on heavy JS rendering that fails in headless mode.
- Always use `--profile "Default"` — this loads the user's saved sessions.
- The browser persists across commands via the daemon. Do NOT call `browser-use close` between steps in a multi-skill workflow.

## Account Picker

Microsoft often shows a "Pick an account" screen even with saved sessions. After opening a URL:

1. Wait 5-8 seconds for the page to load.
2. Run `browser-use state` and look for text like "Pick an account" or role=button with `aria-label=Sign in with ...`.
3. Identify the correct account (the user may have multiple orgs — ask if unclear).
4. Click the account button by its element index.
5. Wait another 5-10 seconds for the app to fully load after account selection.

### Verification

After login, confirm success by checking:
- **Outlook**: page title contains "Outlook" or URL contains `outlook.office.com/calendar`
- **Teams**: page shows chat list or URL contains `teams.microsoft.com`

If the page is still loading (spinner, blank), wait and retry `browser-use state`.

## Cleanup

Only call `browser-use close` when the entire workflow is finished, not between skills.
