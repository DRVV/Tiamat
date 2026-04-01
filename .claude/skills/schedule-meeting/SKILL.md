---
name: schedule-meeting
description: "End-to-end meeting scheduling: check Outlook calendar availability, analyze schedules to find optimal slots, propose times via Teams chat with @mentions, and monitor replies. Use when the user asks to schedule a meeting, find a meeting time, coordinate calendars, or set up a call with multiple people. Chains browser-auth → outlook-calendar → availability-analyzer → teams-chat → /loop. Even if the user just says 'set up a meeting tomorrow' or '会議をセットして', this skill handles the full workflow."
---

# Schedule Meeting — End-to-End Meeting Orchestrator

This skill coordinates the full meeting scheduling workflow: checking calendars, analyzing availability, proposing times via Teams, and monitoring for replies.

## Overview

```
1. Gather inputs        → Who, when, how long, what topic?
2. browser-auth         → Launch authenticated browser
3. outlook-calendar     → Open scheduler, extract everyone's meetings
4. availability-analyzer → Classify meetings, find optimal slots
5. User confirmation    → Present candidates, get approval
6. teams-chat           → Send proposal with @mentions
7. /loop                → Monitor for replies
8. (Optional) Create event → Book the agreed time in Outlook
```

## Step 1: Gather Inputs

Ask the user for (if not already provided):

| Input | Example | Default |
|---|---|---|
| **Attendees** | tanaka, suzuki, yamamoto | (required) |
| **Date range** | 明日, 来週月曜 | tomorrow |
| **Duration** | 30分, 15分でもOK | 30 minutes |
| **Topic/Title** | Sprint planning | (optional) |
| **Urgency** | 今日中に決めたい | normal |

## Step 2: Authenticate

Follow the `browser-auth` skill:
```bash
browser-use --headed --profile "Default" open https://outlook.office.com/calendar
```
Handle account picker if needed.

## Step 3: Extract Calendar Data

Follow the `outlook-calendar` skill:
1. Click "新しいイベント" to create a new event.
2. Add all attendees in the attendee field (type name → select from autocomplete).
3. Open the scheduling assistant ("スケジューラ").
4. Navigate to the target date.
5. Extract meeting blocks for each person using the pixel-to-time DOM extraction method.

## Step 4: Analyze Availability

Follow the `availability-analyzer` skill:
1. Identify the organizer's free time slots on the target date.
2. For each slot, check what each attendee has.
3. Classify attendees' meetings as adjustable (Int./定例) or non-adjustable (Ext./会食).
4. Rank candidate slots.

## Step 5: Present to User

Show the analysis as a table and recommend the top candidates:

```
| 時間帯 | You | PersonA | PersonB | 判定 |
|---|---|---|---|---|
| 15:45-16:00 | 空き | 空き | 空き | 全員空き |
| 11:00-12:00 | 空き | Int.工場管理(○) | Int.ルール説明(○) | 最有力 |
```

Ask the user which slot(s) to propose, or confirm the recommendation.

## Step 6: Send Teams Message

Follow the `teams-chat` skill:
1. Open Teams: `browser-use open https://teams.microsoft.com`
2. Find or create a group chat with all attendees.
3. Compose a message with @mentions for each attendee.
4. Include:
   - Greeting and purpose
   - Top 2-3 candidate time slots with rationale
   - Request for confirmation
   - A "co-authored by Claude Code" footer for transparency
5. Get user confirmation before sending.
6. Send with Enter.

### Message Template

```
@PersonA さん @PersonB さん @PersonC さん

お疲れ様です。明日4/1(水)に{duration}のTeams打合せを設定したく、
予定の調整をお願いできますでしょうか。

皆さんの予定を確認したところ、以下の候補があります：

【候補1】{time1}（{duration}）← {reason1}
【候補2】{time2}（{duration}）← {reason2}
【候補3】{time3}（{duration}）← {reason3}

ご都合いかがでしょうか？問題なければ候補1で会議セットします。

※ This message was co-authored by Claude Code based on Outlook calendar analysis.
```

## Step 7: Monitor Replies

Set up periodic checking with `/loop`:

```
/loop 5m Teams のグループチャットを確認して新しい返信があれば教えて
```

Each check: screenshot the chat and report any new messages. Summarize the current status:
- Who has responded and what they said
- Who is still pending

Adjust the interval based on urgency:
- Urgent: `/loop 2m`
- Normal: `/loop 5m`
- Low priority: `/loop 15m`

## Step 8: Create the Event (Optional)

Once consensus is reached:
1. Navigate back to Outlook calendar.
2. Create a new event at the agreed time.
3. Add all attendees.
4. Set the title and enable Teams meeting.
5. Send the invitation.

## Error Handling

- **Browser session dropped**: Re-run `browser-auth` to re-establish.
- **Outlook slow to load**: Wait 10+ seconds, retry `browser-use state`.
- **No suitable slots found**: Suggest expanding the date range or duration flexibility.
- **Attendee not found in autocomplete**: Try their email address instead of name.
- **Teams message not sending**: Check if the message box is focused, try clicking it again.
