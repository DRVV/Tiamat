# Tiamat — Claude Code Skills for M365 Browser Automation

Claude Code skills that automate Microsoft 365 workflows (Outlook, Teams) through browser automation instead of APIs.

> **⚠️ CAUTION: These skills perform real, irreversible actions on your behalf.** Sending a Teams message, creating a calendar invitation, or @mentioning a colleague cannot be undone. Always review the content and confirm before allowing any outbound action. Claude Code should never send messages or create events without your explicit approval. **You are fully responsible for any actions taken through these skills.**

## Why browser automation over Graph API?

Most M365 automation relies on Microsoft Graph API, which requires Azure AD app registration, admin consent for OAuth scopes, and tenant-level permissions. In many corporate environments, these are locked down or require lengthy approval processes.

This project takes a different approach: **automate the web UI directly** via [browser-use](https://github.com/browser-use/browser-use), reusing the user's existing browser sessions. No API keys, no app registration, no admin approval — if you can use Outlook and Teams in your browser, these skills work.

| | Graph API | Browser Automation (this project) |
|---|---|---|
| Setup | Azure AD app registration + OAuth scopes | Chrome with saved login session |
| Admin approval | Often required | Not needed |
| Auth | OAuth2 client credentials or delegated flow | Existing browser cookies/tokens |
| Stability | Stable structured API | Depends on UI DOM structure |
| Best for | Production services, integrations | Personal productivity, prototyping |

## Skills

### Architecture

```
browser-auth              ← Authenticated browser session (shared foundation)
    ├── outlook-calendar   ← Calendar navigation & data extraction
    │       └── availability-analyzer  ← Meeting classification & free slot finder
    ├── teams-chat         ← Group chat & @mention messaging
    └── schedule-meeting   ← Orchestrator (chains all above + /loop monitoring)
```

### Skill overview

| Skill | Description | Standalone use |
|---|---|---|
| `browser-auth` | Launch Chrome with saved profile, handle M365 account picker | Foundation for all browser skills |
| `outlook-calendar` | Open scheduling assistant, extract meeting data via pixel-to-time DOM mapping | "Check my calendar for tomorrow" |
| `availability-analyzer` | Classify meetings as adjustable (Int./定例) vs non-adjustable (Ext./会食), find optimal slots | "Compare these 5 people's schedules" |
| `teams-chat` | Find/create group chats, send messages with @mentions | "Send a Teams message to this group" |
| `schedule-meeting` | End-to-end: calendar check → analysis → Teams proposal → reply monitoring | "Set up a meeting with 4 people tomorrow" |

## Prerequisites

- [Claude Code](https://claude.ai/claude-code) CLI
- [browser-use](https://github.com/browser-use/browser-use) CLI installed (`browser-use doctor` to verify)
- Google Chrome with a profile that has active M365 sessions (Outlook, Teams)

## Usage

The skills are triggered automatically by Claude Code when relevant. Examples:

```
> Schedule a 30-min meeting with tanaka and suzuki tomorrow
  → triggers schedule-meeting (full workflow)

> Check my Outlook calendar for next Monday
  → triggers outlook-calendar

> Send a message in the Teams group chat with @mentions
  → triggers teams-chat
```

You can also invoke them explicitly via `/schedule-meeting`, `/outlook-calendar`, etc.

## How it works

1. **browser-auth** opens Chrome with `--headed --profile "Default"` to reuse existing M365 login sessions (OAuth tokens stored in cookies/localStorage)
2. **outlook-calendar** creates a new event, adds attendees, opens the scheduling assistant, then extracts meeting blocks from the DOM using pixel-position-to-time mapping (1px = 1min)
3. **availability-analyzer** classifies each meeting by title patterns (`Int.` = adjustable, `Ext.`/`会食` = non-adjustable) and ranks free slots
4. **teams-chat** opens Teams, finds the group chat, and sends a proposal with `@mentions` (using the `autocomplete-picker-item0` DOM pattern)
5. **schedule-meeting** chains all the above and sets up `/loop` for periodic reply monitoring

## Limitations

- **UI dependency**: Outlook/Teams web UI changes can break DOM selectors. The pixel-to-time mapping and element indices may need recalibration.
- **Session expiry**: If browser cookies expire, manual re-login is required. MFA prompts cannot be handled automatically.
- **Single user**: Designed for personal productivity. Uses one user's browser profile and calendar perspective.
- **Japanese UI**: Current DOM selectors and aria-labels are based on Japanese-locale M365. Other locales may need selector adjustments.

## Disclaimer

THIS SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED. THE AUTHORS ARE NOT RESPONSIBLE FOR ANY DAMAGES, DATA LOSS, UNINTENDED MESSAGES SENT, MEETINGS CREATED, OR OTHER CONSEQUENCES ARISING FROM THE USE OF THESE SKILLS. USE ENTIRELY AT YOUR OWN RISK.

## License

[MIT License](LICENSE)
