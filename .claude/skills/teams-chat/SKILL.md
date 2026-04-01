---
name: teams-chat
description: "Navigate to Microsoft Teams, find or create group chats, and send messages with @mentions. Use when the user needs to send Teams messages, create group conversations, mention specific people, or check for new messages in a Teams chat. Handles Japanese UI. Depends on browser-auth for authenticated access."
---

# Teams Chat — Group Chat & @Mention Messaging

This skill navigates Microsoft Teams web app to find or create group chats and send messages with proper @mentions.

## Prerequisites

Follow the `browser-auth` skill to establish an authenticated session first.

## Navigation

```bash
browser-use --headed --profile "Default" open https://teams.microsoft.com
```

Teams is a heavy SPA — wait 8-10 seconds after navigation. The account picker may appear (handle per `browser-auth`). Verify by checking for the chat list in `browser-use state`.

## Finding an Existing Group Chat

### By Chat List

Run `browser-use state` and look for `role=treeitem` elements in the chat sidebar. Group chats show as "Name1, Name2, +N". Click the matching chat by its element index.

### By Search (for less recent chats)

1. Click the search input (usually `id=ms-searchux-input` inside a shadow DOM).
2. Type the search query. Note: the `with:` filter only works for one person at a time.
3. Look for "Group chats" in the search suggestion dropdown and click it to filter results.

### By Creating a New Group Chat

If no existing chat is found:

1. Click the "New items" button (look for `aria-label="New items"` or similar).
2. Select "New message" from the menu.
3. In the "To:" field (`id=people-picker-input`), add recipients one by one:
   - Type a name (e.g., `tanaka hanako`), wait 2 seconds for autocomplete.
   - Click the first matching suggestion (`id=downshift-0-item-0`).
   - Repeat for each recipient.
4. Teams will either create a new chat or navigate to an existing one with those participants.

## Sending a Message with @Mentions

This is the most important interaction. @mentions create notifications for the mentioned people.

### Step 1: Focus the Message Box

The message input is a `contenteditable` div. Find it by:
```javascript
browser-use eval "
var m = document.querySelector('[id*=\"new-message\"][contenteditable=true]');
m ? m.id : 'not found';
"
```
Then click/focus it.

### Step 2: Type Text and Insert Mentions

For each @mention in the message:

1. Type the text before the mention normally with `browser-use type "お疲れ様です。"`.
2. Type `@` followed by the person's name: `browser-use type "@PersonA"`.
3. **Wait 2 seconds** for the autocomplete popup to appear.
4. Verify the popup exists:
   ```javascript
   browser-use eval "
   var item = document.getElementById('autocomplete-picker-item0');
   item ? item.textContent.trim().substring(0,30) : 'not found';
   "
   ```
5. Click the first suggestion:
   ```javascript
   browser-use eval "document.getElementById('autocomplete-picker-item0').click(); 'clicked'"
   ```
6. Continue typing the rest of the message.

### Step 3: Compose the Full Message

Alternate between normal text and @mentions:

```
browser-use type "@PersonA"     → wait → click autocomplete
browser-use type "さん "
browser-use type "@PersonB"   → wait → click autocomplete
browser-use type "さん "
browser-use type "@PersonC"    → wait → click autocomplete
browser-use type "さん\n\nお疲れ様です。本文..."
```

### Step 4: Send

```bash
browser-use keys "Enter"
```

### Step 5: Verify

Take a screenshot or run `browser-use state` to confirm the message appeared in the chat.

## Checking for New Messages

To monitor a chat for replies:

1. Navigate to the chat (or it may already be open).
2. Take a screenshot: `browser-use screenshot /tmp/teams_check.png`.
3. For text extraction, use `browser-use eval` to read recent messages from the DOM.
4. Compare with previously seen messages to identify new ones.

This can be combined with `/loop` for periodic monitoring:
```
/loop 5m Check Teams chat for new replies
```

## Tips

- Teams often shows a language change banner ("Language changes detected"). Dismiss or ignore it.
- The "<Name> is out of office and may not respond" banner is informational — messages still get delivered.
- If the message box is not responding to `browser-use type`, try clicking it first via `browser-use eval` with `.click()` and `.focus()`.
- For long messages, `browser-use type` works well — it handles newlines and Japanese text.
