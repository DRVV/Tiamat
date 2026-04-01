---
name: availability-analyzer
description: "Analyze calendar data to classify meetings as adjustable or non-adjustable, and find common free time slots across multiple people. Use when the user wants to find meeting times for a group, identify reschedulable meetings, or analyze scheduling conflicts. Works with structured meeting data (from outlook-calendar skill or any similar source). Does not require browser access."
---

# Availability Analyzer — Meeting Classification & Free Slot Finder

This skill takes structured meeting data for multiple people and produces a ranked list of available time slots, factoring in which existing meetings could realistically be moved.

## Input

Structured meeting data per person, typically from the `outlook-calendar` skill:

```
Person: Tanaka, Hanako
- 09:00-11:00: Int. Weekly Team Standup
- 11:30-12:00: [Int.] 1on1 with Manager
- 15:10-15:40: 【訪問】Client Office Meeting
- 18:00-21:00: 【会食】Client Dinner
```

Also needed: the organizer's own free time slots and the desired meeting duration.

## Meeting Classification

Classify each meeting by its title and metadata to determine whether the attendee could realistically move it.

### Adjustable (調整可能)

These are internal, routine, or flexible meetings. Patterns to match:

| Pattern | Example | Reason |
|---|---|---|
| `Int.` prefix | Int.日東提案相談 | Internal meeting |
| `定例` | 定例Int.M社AIの件 | Regular recurring meeting |
| `1on1` / `1:1` | 1on1(takagi) | One-on-one (easy to reschedule) |
| `Block` / `ブロック` | ブロック（優先順位をつけて...） | Self-imposed block |
| `block_` prefix | block_[int.ClientA]_朝会 | Block for another meeting |
| `TP` (タッチポイント) | 保科さん-貝沼Weekly TP | Internal touchpoint |
| `Weekly` | Open AI Weekly Meeting | Recurring weekly |
| `Int Call` | 【Int Call】ムラタ施策検討 | Internal call |
| `Private Appointment` | Private Appointment | Personal block |
| `朝会` / `夕会` | Int._ClientA_.製造朝会 | Morning/evening standup |

### Non-adjustable (調整不可)

These involve external parties, physical commitments, or high-stakes events. Patterns to match:

| Pattern | Example | Reason |
|---|---|---|
| `Ext.` prefix | Ext.PEX/ACN_人事領域 | External meeting |
| `会食` | 【会食】ClientCorp 田中様 | Business dinner |
| `訪問` / `ご訪問` | 【品川ご訪問】ClientCorp 様 | Physical visit |
| External venue | EW社汐留ビル4F 403応接室 | Offsite location |
| `Dinner` | Int Dinner @京都 | Dinner event |
| `Townhall` | Japan Townhall Meeting | Company-wide event |
| `Global` | AI & Data Global MD kickoff | Global event |
| Physical location names | Restaurant name, Client HQ | Physical venue |

### Ambiguous → Default to Non-adjustable

When a meeting title doesn't clearly match either category, treat it as non-adjustable. It's safer to miss a potential slot than to suggest moving an important meeting.

### Context-dependent patterns

Some patterns need context:
- `[ClientA Ext.]` → External with client, non-adjustable
- `[ClientA Int.]` → Internal within project, adjustable
- `Ad-hoc` → Usually adjustable but check the attendees
- `確定：` prefix → "Confirmed" — lean toward non-adjustable

## Free Slot Algorithm

### Step 1: Identify the organizer's free times

From the organizer's own calendar, extract all gaps between meetings on the target date.

### Step 2: For each free slot, check attendees

For each of the organizer's free times, check what each attendee has:
- **Free**: No conflict. Best case.
- **Adjustable meeting**: Has a meeting but it's classified as adjustable. Flag with the meeting title.
- **Non-adjustable meeting**: Cannot use this slot for this person.

### Step 3: Rank candidates

Rank slots by preference:
1. **All attendees free** → Best
2. **All conflicts are adjustable** → Good (note which meetings need moving)
3. **Some non-adjustable conflicts** → Present but flag clearly

Within the same tier, prefer:
- Longer continuous slots over fragmented ones
- Business hours (9:00-18:00) over early morning or late evening
- Slots with fewer total conflicts

### Step 4: Consider minimum duration

The user may accept 15-minute slots. Filter by the requested duration. Even a 15-minute gap can be valuable — don't dismiss it.

## Output Format

Present results as a clear table:

```
| 時間帯 | You | PersonA | PersonB | 判定 |
|---|---|---|---|---|
| 11:00-12:00 | 空き | [Int.]定例会議(Int.○) | Int.1on1(Int.○) | 最有力 |
| 15:45-16:00 | 空き | 空き | 空き | 全員空き |
| 13:00-14:00 | 空き | Private(Int.○) | Ext.Client定例(Ext.×) | PersonB× |
```

Include a summary recommendation with the top 2-3 candidates and rationale.
