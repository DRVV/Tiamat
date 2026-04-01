---
name: outlook-calendar
description: "Navigate to Outlook calendar, open the scheduling assistant, and extract meeting/availability data from the calendar grid. Use when the user needs to check calendar availability, find free time slots, view existing meetings, or compare multiple people's schedules in Outlook. Handles Japanese UI. Depends on browser-auth for authenticated access."
---

# Outlook Calendar — Scheduling Assistant & Data Extraction

This skill navigates Outlook's web calendar, uses the scheduling assistant to visualize multiple attendees' availability, and extracts structured meeting data from the DOM.

## Prerequisites

Follow the `browser-auth` skill to establish an authenticated session first.

## Navigation

```bash
browser-use --headed --profile "Default" open https://outlook.office.com/calendar
```

Wait for the calendar to fully render (8-10 seconds). Verify by checking `browser-use state` for calendar elements like `aria-label=新しいイベント`.

## Viewing a Specific Date

The mini calendar in the left sidebar has day buttons with `aria-label` like `1, 4 月, 2026`. Click the target date to navigate.

## Opening the Scheduling Assistant

To compare multiple people's availability:

1. Click the "新しいイベント" (New Event) button.
2. Add attendees in the "必須出席者を招待します" field:
   - Click the field, type a name (e.g., `tanaka`), wait 2-3 seconds for autocomplete suggestions.
   - Run `browser-use state` to find the suggestion element (usually in a `FloatingSuggestionsList`).
   - Click the correct suggestion by index.
   - Repeat for each attendee.
3. Click "スケジューラ" (Scheduler) button to open the scheduling assistant view.

The scheduling assistant shows a timeline grid with one row per attendee, colored blocks for busy/tentative times, and suggested meeting slots.

## Extracting Suggested Time Slots

The scheduler provides built-in time suggestions with availability info. Look for elements like:

```
2026/04/01 (水) 15:45 - 16:00。Sato, Taro さんは空いています。
Tanaka, Hanako さんは別の会議に出席中の可能性があります。
```

These are accessible via `browser-use state` as button elements with detailed `aria-label` text.

## Extracting Detailed Meeting Data (Pixel-to-Time Mapping)

The scheduling assistant grid renders meeting blocks as positioned `<div>` elements. To extract full meeting details including titles:

### Step 1: Identify the Grid Structure

```javascript
browser-use eval "
var g = document.querySelector('[aria-label*=\"空き時間\"]');
var inner = g.firstElementChild;
var rows = inner.children[2]; // The row container
// rows.children[2] = Organizer's meetings
// rows.children[3] = Attendee 1's meetings
// rows.children[4] = Attendee 2's meetings
// rows.children[5] = Attendee 3's meetings
'Row count: ' + rows.children.length;
"
```

### Step 2: Calibrate Pixel-to-Time Ratio

Find a meeting with a known time (from your own calendar), note its `style.left` pixel value, and calculate:

```
date_midnight_px = known_meeting_px - (hours * 60 + minutes)
```

The observed ratio is **1 pixel = 1 minute**. Each new day starts 1440px after the previous day's midnight.

### Step 3: Extract Meeting Blocks per Person

```javascript
browser-use eval "
var g = document.querySelector('[aria-label*=\"空き時間\"]');
var rows = g.firstElementChild.children[2];
var personRow = rows.children[N]; // N = person index
var meetings = [];
for (var i = 0; i < personRow.children.length; i++) {
  var m = personRow.children[i];
  if (m.style && m.style.left) {
    var l = parseInt(m.style.left);
    if (l >= START_PX && l < END_PX && m.textContent.trim().length > 3) {
      meetings.push(l + '|' + m.style.width + '|' +
        m.textContent.trim().replace(/\\n/g,' ').substring(0,90));
    }
  }
}
meetings.join('\\n');
"
```

Replace `START_PX` / `END_PX` with the pixel range for the target date (calculated from calibration).

### Step 4: Convert Pixels to Times

For each meeting block:
- `start_time = (left_px - date_midnight_px) / 60` → hours from midnight
- `duration = width_px` → minutes
- `end_time = start_time + duration / 60`

## Output Format

The extracted data for each person should look like:

```
Person: Tanaka, Hanako
- 09:00-11:00 (120min): Int. Weekly Team Standup Microsoft Teams 会議
- 11:30-12:00 (30min): [Int.] 1on1 with Manager
- 15:10-15:40 (30min): 【訪問】Client Office Meeting
- 18:00-21:00 (180min): 【会食】Client Dinner
```

Pass this structured data to the `availability-analyzer` skill for classification and free-slot calculation.

## Notes

- The scheduling assistant grid can span multiple days. Navigate forward/backward using arrow buttons next to the date header.
- The grid loads lazily — scroll or navigate to ensure the target date's data is rendered.
- Meeting blocks from the DOM include the full title and location, which is essential for the availability-analyzer to classify meetings.
