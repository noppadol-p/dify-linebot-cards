# Line Bot (Product Cards) — fork for Dify

Fork of [kevintsai1202/difyplugin](https://github.com/kevintsai1202/difyplugin) (MIT) by @kevintsai1202, with one addition: **product cards** (list or carousel) with a **More** button.

If the Dify answer contains a fenced `cards` block, the block is removed from the text and sent to LINE as a Flex message:

````
แนะนำผ้าโปโลครับ
```cards
{"items": [{"name": "ผ้าโปโล / Polo Fabric", "code": "DD610", "gsm": "210 gsm",
            "url": "https://www.jongstit.com/th/product/8672", "image": "https://www.jongstit.com/en/images/og-xxxx.jpg"}],
 "more": "ผ้าโปโล"}
```
````

- `items`: up to 10 · only `https://` links/images are used (LINE requires JPG/PNG, not WebP) · a plain JSON array of items also works
- `more` (optional): topic for the More button/card · tapping it sends the **More Message** (e.g. `ดูเพิ่ม: ผ้าโปโล`) back to the bot
- Invalid JSON or missing closing fence → handled; the rest is sent as plain text

Endpoint settings:

| Setting | Default | Notes |
|---|---|---|
| Product Card Template | `carousel` | `list` = one bubble: header + rows (48px image · 1-line name · `code · gsm`) + More button · `carousel` = swipe cards + More card · `overlay` = swipe 3:4 photo cards with name and `code · gsm` on a dark bar + dark More card |
| List Template Header | `Recommended · {count}` | e.g. `ผ้าแนะนำ · {count} รายการ` |
| Product Card Size | `nano` | carousel / overlay bubble size: nano / micro / kilo / mega |
| Product Card "More" Label | `More` | empty = no More button/card |
| Product Card "More" Message | `More: {query}` | `{query}` = `more` topic |
| Show Spec / Show Button | false | carousel: show spec line / button (otherwise the whole card is tappable) |
| Product Card Button Label | `View` | used when Show Button is on |

Plugin ID `nopame/linebot_cards` so it can be installed next to the original `kevintsai/linebot`.

Install on Dify: Plugins → Install → GitHub → `https://github.com/nopame/dify-linebot-cards` → latest release → `linebot_cards.difypkg` (unsigned, shows LOCAL PLUGIN · "starting" ~3 min). Upgrading keeps the endpoint and its webhook URL.

Changes: 0.1.5 overlay template · 0.1.4 list template · 0.1.3 More card, nano default, 1-line names · 0.1.2 spec/button settings, tappable card

## System overview

A LINE OA AI chatbot built with this plugin connects three systems:

```
Customer (LINE app)
      │  text / image
      ▼
1. LINE (LINE OA + Messaging API) ── webhook ──▶ 2. Dify (this plugin + chat app: knowledge base, workflow)
      ▲                                                  │
      │  text / Flex product cards                       ▼
      └──────────────────────────────────────── 3. AI Model (LLM provider configured in Dify)
```

| # | System | Role | Setup |
|---|---|---|---|
| 1 | **LINE** (LINE OA + Messaging API) | Channel where customers chat; sends webhooks, displays replies and cards | LINE Developers Console: Messaging API channel → copy **Channel Secret** and **Channel Access Token** into the plugin endpoint; set the endpoint's URL as the **Webhook URL** |
| 2 | **Dify** (knowledge base + workflow) | The bot's brain. The plugin (this repo) runs inside Dify and bridges LINE ↔ the chat app: conversation memory, image handling, Markdown/card formatting | Install the plugin, create an endpoint, select the chat app; put product data in a knowledge base |
| 3 | **AI Model** | Generates the answers | Add the model provider and API key under Dify → Settings → Model Provider (the plugin itself does not call models) |

Product card images and links are plain URLs (e.g. the product website), not a separate integration — they must be `https://` and JPG/PNG.

---

# Line Bot Plugin Integration Guide
Author: @kevintsai1202 (https://github.com/kevintsai1202/difyplugin.git)
Version: 0.0.6
Type: extension

## What's Changed
# 0.0.6
  1. Security: Upgrade dify_plugin to 0.7.4 and Werkzeug to >=3.1.6 (fixes GHSA-29vq-49wr-vm6x / CVE-2026-27199, GHSA-87hc-h4r5-73f7 / CVE-2026-21860 and related safe_join issues).
  2. Manifest: fix meta.version semantics, add repo field, correct storage size. (Requires Dify 1.11.0 or newer; `minimum_dify_version` is intentionally not set because Dify Cloud hides debugging plugins that declare it.)
  3. Image messages no longer need a Dify API Key. The plugin caches the image briefly and serves it to Dify from its own signed endpoint (`GET /img/<token>`, 10-minute expiry), which works on Dify Cloud where SDK-uploaded files are rejected by the file-ownership check. If a Dify API Key is set, the image is instead uploaded into Dify through the App API as the same end-user Dify runs the app with, so it appears in Dify's file storage. Temporary files are no longer written to /tmp.
  4. Reliability: reply automatically falls back to push when the reply token has expired (long Dify responses); Dify calls time out after 110s with a friendly message instead of silently failing; webhook events are de-duplicated by webhookEventId; long answers are split at the 5000-char LINE limit and capped at 5 messages.
  5. UX: "typing" loading animation while Dify is working; optional welcome message on follow; LINE display name passed to Dify as an input variable (default `displayName`).
  6. Debug Mode setting: when on, error details are sent back to the LINE user for troubleshooting.
  7. Refactor: logic split into `core/` (line_client, dify_service, formatting, storage) with unit tests under `tests/`; `line-bot-sdk` dependency removed in favour of direct Messaging API calls.

# 0.0.5
  1. Fix/New Feature: When group_id (LINE group chat), room_id (chat room) exist, Session uses group_id or room_id to save conversation_id. The effect is that group chats on Dify will maintain the same conversation. thanks to [@ryantsai](https://github.com/ryantsai]
  2. New Feature: When the message contains markdown, send to LINE as FlexMessage. Can be adjusted in Plugin parameters, default is off. thanks to [@ryantsai](https://github.com/ryantsai]
  3. New Feature: Image upload uses Dify API URL parameterization, supports community edition scenarios. thanks to [@ryantsai](https://github.com/ryantsai]

# 0.0.4
  1. Add the /clearconversationhistory command, thanks to [@ryantsai](https://github.com/ryantsai]
    When a user enters it on LINE, it will clear the session storage, and the next message sent to Dify will start a brand-new, clean session.
  2. Image message handling, thanks to [@ryantsai](https://github.com/ryantsai]
    Generate responses based on the uploaded images.
  3. Message Handling Enhancement, thanks to [@ryantsai](https://github.com/ryantsai]
    Added support for Markdown image URLs. `[url](http://xxx.xxx)`
  4. Handle image content in responses[@ryantsai](https://github.com/ryantsai]
    Ensure that generated images are properly displayed on LINE.
  5. Identifier Retrieval Support, thanks to [@jimcchi](https://github.com/jimcchi]
    Capture user_id, room_id, and group_id from incoming messages.

## Plugin Overview
The Line Bot plugin integrates the Dify chat workflow application with the Line Official Account Messaging API. It enables users to interact with AI through a Line Official Account. The plugin only processes message reception and responses; it does not store any user information.

## Setup Steps
Follow these steps to install and configure the Line Bot plugin:
1. Create a Provider and Messaging API Channel
  Go to the [LINE Developers](https://developers.line.biz) website。 
  <img src="./_assets/2025-03-10 20 34 06.png" width="600" />

2. Copy the Channel Secret and Channel Access Token of the Messaging API
  - Navigate to the Basic settings page.
  - Copy the Channel Secret (if it hasn’t been generated yet, click "Issue" to create one).
  <img src="./_assets/2025-03-10 21 07 14.png" width="600" />
  - Navigate to the Messaging API page.
  - Enable Use Webhook.
  - Copy the Channel Access Token (if it hasn’t been generated yet, click "Issue" to create one).
  <img src="./_assets/2025-03-10 21 06 36.png" width="600" /> 

3. Set Up the Dify Line Bot Endpoint
  - Set an Endpoint Name.
  - Paste the Channel Secret and Channel Access Token.
  - (Optional) Dify API Key and API URL: leave empty in most cases; images are served to Dify by the plugin itself. Fill them only if you want uploaded images stored inside Dify (the key must belong to the same App selected above).
  - Set the image variable, and ensure that the workflow also configures the same file variable.
  - Select a Chat Workflow. 
  - (Optional) Welcome Message, Debug Mode, and whether to pass the LINE display name to Dify (variable name defaults to `displayName`; add it as an input variable in your Chatflow to use it).
  <img src="./_assets/440135816-e30b5969-f51f-4afa-aaeb-e79cf5e2f197.png" width="600" />
  <img src="./_assets/2025-04-29 16 33 49.png" width="600" />
  <img src="./_assets/2025-04-29 16 36 50.png" width="600" />
  <img src="./_assets/2025-04-29 16 37 05.png" width="600" />

4. Save and Copy the Line Bot Webhook URL
  <img src="./_assets/2025-03-10 21 02 33.png" width="600" />

   **Shortcut (automatic):** instead of step 5, open the `GET /setup` URL of this endpoint in a browser, check the Webhook URL, enter your Channel Secret and click **Set webhook**. The plugin sets the Webhook URL in LINE through the Messaging API, sends a test event, and tells you whether "Use webhook" is on. Your Channel Secret is required so nobody else can redirect your webhook.

5. Set the Webhook URL and Verify
  - Return to the Messaging API page on the LINE Developers platform.
  - Paste the Webhook URL obtained in the previous step.
  - Verify the Line Bot. 
  <img src="./_assets/2025-03-10 21 03 50.png" width="600" /> 
  <img src="./_assets/2025-03-10 21 08 36.png" width="600" />
6. Use Line to add the Line Official Account and start chatting with AI.
  <img src="./_assets/S__320659478.jpg" width="600" />

  /clearconversationhistory
  <img src="./_assets/2025-04-29 16 52 05.png" width="600" />

  Describe the image
  <img src="./_assets/2025-04-29 16 55 41.png" width="600" />

  Generation image
  Sample ChatFlow on Dify using gpt-image-1 for generation(DSL file can be imported into Dify)
  <img src="./_assets/437889599-42f6c682-3705-4e83-b00b-bcee18a5ec59.png" width="600" />

  <a href="https://github.com/user-attachments/files/19927343/LinebotImageChatSample.zip">LinebotImageChatSample.zip</a>

  FlexMessage
   <img src="./_assets/440135990-6a4e05b3-9679-445e-bbc6-9acfd413a026.png" width="600" />
## Development notes
- Run unit tests with `python -m pytest tests`.
- **Rule: the setup prompt always resets.** Each run of the master prompt (`docs/prompts/setup.md`) deletes what an earlier run created (the crawled `docs/knowledge/jongstit/products/` and `categories/`, the Dify Knowledge base, Chatflow app, plugin, endpoint) and builds it again. It keeps the existing system only when the user says so explicitly ("ทำต่อจากระบบเดิม"). Chrome logins, the user's own API keys and the hand-written `docs/knowledge/jongstit/company/` documents are kept.
- **Rule: OpenRouter key.** `python scripts/openrouter_key.py` keeps a working `OPENROUTER_API_KEY` from `.setup.env`; if there is none and OpenRouter is not signed in, it signs up / signs in at once with the first Gmail account (Google account chooser), creates a key and saves it to `.setup.env` without printing it.
- **Rule: fully automatic.** `python scripts/auto_setup.py` runs every step in a row (crawl, OpenRouter key, Dify). A platform that is already signed in goes straight to the next step; the scripts click every button themselves. The user only watches (Google email/password once, if the Chrome profile was never signed in).
- Browser automation uses Google Chrome with its own profile (`%LOCALAPPDATA%\dify-linebot-cards-chrome`); cookies are saved and restored, so closing the browser does not log the user out.
- Product knowledge for the course: `python scripts/crawl_jongstit.py` writes https://dev.jongstit.com data to `docs/knowledge/jongstit/products|categories` (rebuilt each run); `company/` holds hand-written company documents.
- Remote debugging on Windows: start with `GEVENT_RESOLVER=block python -m main` (or set the variable in .env); without it gevent's thread-pool resolver can crash the process with an access violation after several HTTPS requests. Linux runtimes are unaffected.
