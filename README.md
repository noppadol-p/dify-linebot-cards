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

## Requirements

### Programs on the computer

| Program | Version | Needed for | Check | If the computer does not have it |
|---|---|---|---|---|
| **Python** | 3.12 or newer | plugin, setup scripts, tests | `py -3 --version` (Windows) / `python3 --version` | Windows: `winget install Python.Python.3.12` or https://www.python.org/downloads/ (tick "Add python.exe to PATH") · macOS: `brew install python@3.12` · Ubuntu/Debian: `sudo apt install python3.12 python3.12-venv` |
| **Google Chrome** | current | setup automation (LINE, Dify, OpenRouter pages) | open Chrome | Windows: `winget install Google.Chrome` · macOS: `brew install --cask google-chrome` · Linux: https://www.google.com/chrome/ |
| **Claude Desktop**, **Claude Code** (VS Code) or **Codex** | current | running [START.MD](START.MD) (Codex reads [AGENTS.md](AGENTS.md)) | | https://claude.com/download |
| git | any | cloning the repo (optional: a ZIP download also works) | `git --version` | Windows: `winget install Git.Git` · macOS: `xcode-select --install` · Linux: `sudo apt install git` |
| tkinter | (part of Python) | only the optional `env_check.py --ask` key window | `python -c "import tkinter"` | Windows/macOS: included · Linux: `sudo apt install python3-tk` |

Playwright drives the installed Google Chrome (`channel="chrome"`), so `playwright install` (its own browser download) is not needed.

### Python packages

| File | What it is | Installed by |
|---|---|---|
| [requirements.txt](requirements.txt) | Plugin runtime: `dify_plugin`, `Werkzeug`, `gevent`, `requests`, `markdown-it-py`. Packed into `linebot_cards.difypkg`; Dify installs it on its server. Do not add setup tools here. | Dify (and the line below) |
| [requirements-setup.txt](requirements-setup.txt) | Everything for this computer: `requirements.txt` + `playwright` (browser automation), `pytest` (tests, readiness check), `PyYAML`. Not packed into the plugin. | you / START.MD |

Install (START.MD step 2 does this for you):

```bash
# Windows
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements-setup.txt
# macOS / Linux
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-setup.txt
```

Check: `.venv\Scripts\python -m pytest tests -q` (all tests pass) and `.venv\Scripts\python scripts\readiness_check.py --offline`.

### Accounts

- **OpenRouter** API key (https://openrouter.ai/keys): put it in `.env` (`OPENROUTER_API_KEY=`); free models work without credits.
- **LINE** account for LINE Official Account Manager (https://manager.line.biz).
- **Dify Cloud** account (https://cloud.dify.ai); the free Sandbox plan is enough.

## Quick start (START.MD)

**Thai step-by-step manual with screenshots:** [docs/manual/README.md](docs/manual/README.md) (PDF: [docs/manual/manual-th.pdf](docs/manual/manual-th.pdf)); every picture has orange notes that point at what to click or check. Rebuild: `python scripts/build_manual_pdf.py`.

**Teaching deck (class / executives):** [docs/doc.pdf](docs/doc.pdf), source in `docs/slides/project/`. Rebuild: `python scripts/build_deck_pdf.py`.

[START.MD](START.MD) is the only prompt you need. It checks your settings and logins first, then runs the whole setup automatically (crawl products → OpenRouter key → LINE OA → Dify knowledge, app, plugin, endpoint → LINE webhook).

### Before you start

- Windows, macOS or Linux with **Python 3.12+** and **Google Chrome**: see [Requirements](#requirements) for what to install if the computer does not have them.
- **Claude Desktop (Code tab)**, **Claude Code in VS Code** or **Codex** (Desktop / VS Code), with this project folder selected. All of them follow the same prompts and stop at the same points ([AGENTS.md](AGENTS.md) points Codex to them).
- An **OpenRouter API key** (https://openrouter.ai/keys). You put it in `.env` yourself; never paste it in the chat.
- A LINE account (for LINE Official Account Manager) and a Dify Cloud account (https://cloud.dify.ai).

### How to use it

1. Open [START.MD](START.MD), copy the prompt in the box (Copy button at the top right of the box) and paste it into Claude.
2. **`.env` check** (`scripts/env_check.py`). If `.env` is missing it is created from `.env.example`. If `OPENROUTER_API_KEY` is missing or empty, Claude shows a red warning and stops; no browser is opened yet. Open `.env`, paste your key after `OPENROUTER_API_KEY=`, save, and type **ทำต่อ**.
3. **Python environment.** Claude creates `.venv` and installs the requirements (first run only).
4. **Login check** (`scripts/open_logins.py --no-wait`). The project Chrome opens on your screen and stays open: tab 1 = LINE Official Account Manager, tab 2 = Dify (Thai menus), tab 3 = LINE Developers Console (its sign-in is separate from the OA Manager; the setup reads the LINE token there). Sign in on any tab that is not signed in; the scripts never type or click on login pages. Claude names the systems that still need a login in red and waits; type **ทำต่อ** when you are done (the same tabs are reused).
5. **Automatic setup.** When both systems are signed in (`DONE`), Claude checks that no other setup is running (`scripts/setup_status.py`) and starts the master prompt (`docs/prompts/setup.md` → `scripts/auto_setup.py`) without waiting for you. It reports progress every 1–2 minutes and ends with a pass / fail table.
6. If Dify signs out during the setup, Claude shows a red warning (`WAITING FOR USER: Dify is not signed in`). Sign in on the Dify tab and type **ทำต่อ**. Dify is never signed in automatically.
7. **Test in LINE.** When the setup is done, the AI asks you in red to add the LINE OA as a friend and type `มีสินค้าแนะนำไหม`, then waits for **ทำต่อ**.

**Stop points.** Every step that needs you (key in `.env`, logins, Google password, LINE reCAPTCHA, the LINE test, the class exercise) works the same way in every tool: a red ```diff warning, the AI stops and does nothing more, and the message ends with หากทำแล้ว ให้พิมพ์คำว่า "ทำต่อ". The full list is the table "จุดหยุดรอผู้ใช้" in [docs/prompts/setup.md](docs/prompts/setup.md).

**Class mode** (`CLASS_MODE=1` in `.env`): everyone runs the automatic setup together, but the FAQ document is held back (built to `docs/knowledge/dify/class/faq.md`, not uploaded). After the LINE test each learner asks FAQ questions, uploads `faq.md` into the Knowledge themselves (`scripts/class_check.py --open` opens the page; chunk separator `\n\n`, max length 600, overlap 0, and untick "remove all URLs and e-mail addresses" so the FAQ keeps its links), checks it with `scripts/class_check.py` (`DONE` / `NOT YET`) and asks again to see the bot use the new knowledge (setup.md step 6).

### Example

```text
You:     (paste the prompt from START.MD)
Claude:  - 🔴 ยังไม่มี OPENROUTER_API_KEY ใน .env: เปิดไฟล์ .env แล้ววาง OpenRouter key ต่อท้าย OPENROUTER_API_KEY= แล้วบันทึกไฟล์ (ห้ามวาง key ในแชท)
         หากใส่แล้ว ให้พิมพ์คำว่า "ทำต่อ"
You:     (put the key in .env and save) ทำต่อ
Claude:  OK: OPENROUTER_API_KEY is set in .env (key hidden)
         เปิด Chrome แล้ว: แถบที่ 1 LINE, แถบที่ 2 Dify, แถบที่ 3 LINE Developers Console
         - 🔴 กรุณา login ระบบเหล่านี้ให้ครบก่อน: LINE Official Account Manager (แถบที่ 1), Dify (แถบที่ 2), LINE Developers Console (แถบที่ 3) ในหน้าต่าง Chrome ที่เปิดค้างไว้บนหน้าจอ
         หากทำแล้ว ให้พิมพ์คำว่า "ทำต่อ"
You:     (sign in on the tabs) ทำต่อ
Claude:  DONE: LINE (OA Manager, Developers Console) and Dify are signed in
         ตรวจครบแล้ว เริ่มติดตั้งอัตโนมัติ ...
         (status every 1-2 minutes, then a pass / fail table)
```

You can also run the checks yourself:

```bash
py -3 scripts/env_check.py                          # Windows (macOS/Linux: python3) -> CREATED / OK / MISSING
.venv\Scripts\python scripts\open_logins.py --no-wait  # -> DONE (exit 0) / WAITING: not signed in: ... (exit 3)
.venv\Scripts\python scripts\setup_status.py         # what the setup is doing now
```

### Good to know

- **Every run is a reset:** what an earlier run made (Dify knowledge, app, plugin, endpoint, crawled products) is deleted and built again. To keep it, say "ทำต่อจากระบบเดิม".
- **Keys never go through the chat.** The OpenRouter key is typed into `.env` only; the LINE Channel Secret / Access Token and the Dify remote-debug key are written by the scripts to `.setup.env`. Claude never reads these two files and never shows a secret. Screenshots that would show a secret are not taken.
- `.env` = what you set (shop name, LINE OA details, OpenRouter key, models); `.setup.env` = what the setup makes. Both are git-ignored.
- The project Chrome uses its own profile (`%LOCALAPPDATA%\dify-linebot-cards-chrome`), not your normal Chrome. Logins are remembered for the next run, and the window stays open until the setup finishes.
- Run one setup at a time: two runs share the same Chrome and Dify workspace and break each other.
- Free Dify plan: each knowledge upload reserves vector space for 30 minutes. If `dify-knowledge` fails, follow the troubleshooting table in `setup.md` instead of retrying at once.
- Default models (in `.env.example`): LLM `z-ai/glm-5.3-flash`; only models listed in `.env` are used. The setup also saves the OpenRouter key at provider level in Dify (name `linebot-cards`); without it the bot answers "Sorry, something went wrong" (Dify log: `Model is not configured`). Fix an installed system with `--only dify-models`.
- The crawled product files (`docs/knowledge/jongstit/products/`, `categories/`) are not in git: the `crawl` task builds them fresh on every run. `company/` (hand-written) stays in git.
- If a secret was ever shown (chat, screenshot), issue a new one (LINE Developers > Basic settings > Channel secret > Issue) and continue with `--from line`.
- Problems met in live runs and how the setup handles them: [docs/prompts/setup.md](docs/prompts/setup.md) "ปัญหาที่เคยเจอและระบบจัดการเองแล้ว"; user troubleshooting: [docs/manual/README.md](docs/manual/README.md) section 9.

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
**Automatic setup (recommended):** use [START.MD](START.MD), see [Quick start](#quick-start-startmd) above. It checks `.env`, opens the project Chrome (tab 1 = LINE login, tab 2 = Dify login, tab 3 = LINE Developers Console login) and keeps it open until you have signed in, then goes on by itself to the master prompt ([docs/prompts/start.md](docs/prompts/start.md) → `setup.md`), which runs the whole setup.

Manual setup: follow these steps to install and configure the Line Bot plugin:
1. Create a Provider and Messaging API Channel
  Go to the [LINE Developers](https://developers.line.biz) website. 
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
- **Rule: the setup prompt always resets.** Each run of the master prompt (`docs/prompts/setup.md`) deletes what an earlier run created (the crawled `docs/knowledge/jongstit/products/` and `categories/`, the Dify Knowledge base, Chatflow app, plugin, endpoint) and builds it again. It keeps the existing system only when the user says so explicitly ("ทำต่อจากระบบเดิม"). Chrome logins, the user's own API keys and the hand-written `docs/knowledge/jongstit/company/` documents are kept. Reset means everything old is deleted, not only exact names: every Dify app and Knowledge whose name starts with the shop name (`LINE_DISPLAY_NAME`, e.g. older "Jong Stit สินค้า"), our plugin and all its endpoints, and our model credentials; leftovers fill the free plan's quotas (vector space, documents).
- **Rule: START.MD first.** [START.MD](START.MD) checks `.env` (`scripts/env_check.py`: red warning and stop when `OPENROUTER_API_KEY` is missing or empty) and the LINE / Dify logins (`scripts/open_logins.py`: Chrome opens and stays open, red warning naming the systems not signed in); the user types "ทำต่อ" after fixing it. Only when everything passes does it start the master prompt.
- **Rule: OpenRouter key.** `python scripts/openrouter_key.py` uses a working `OPENROUTER_API_KEY` from `.env` first (START.MD requires it; an invalid one stops with a message), else a working key from `.setup.env`; if there is none and OpenRouter is not signed in, it signs up / signs in at once with the first Gmail account (Google account chooser), creates a key and saves it to `.setup.env` without printing it.
- **Rule: fully automatic.** `python scripts/auto_setup.py` runs every step in a row (crawl, OpenRouter key, LINE, Dify). A platform that is already signed in goes straight to the next step. Dify is never signed in automatically: if it is signed out mid-run the script prints `WAITING FOR USER: Dify is not signed in` and waits for the user. For OpenRouter the scripts click the buttons themselves (Google email/password once, if the Chrome profile was never signed in).
- **Rule: one run at a time.** Check `python scripts/setup_status.py` before a new run; two runs share the same Chrome and Dify workspace. `python scripts/dify_setup.py --inventory` lists what is in the Dify workspace (names only); `--wipe-all` deletes everything, only when the user asks.
- **Rule: no secrets in chat or screenshots.** Keys are never printed, read from `.env` / `.setup.env` by the AI, or pasted in chat. Screenshots of pages that show a LINE secret or token are skipped.
- **Rule: knowledge is prepared before Dify.** `docs/knowledge/dify/` holds the ready-made files (built by `scripts/knowledge_build.py`, one block = one chunk). The `knowledge-check` task checks them and previews retrieval on this computer; only checked files are uploaded, once. Never upload to Dify to test a change: the free plan reserves vector space for 30 minutes per upload.
- **Rule: tasks.** The setup is 11 tasks (`crawl`, `openrouter`, `knowledge-check`, `line`, `dify-reset`, `dify-models`, `dify-knowledge`, `dify-app`, `dify-plugin`, `dify-endpoint`, `line-webhook`). Done tasks are kept in `.setup.progress.json`. When a task fails, fix it and continue with `python scripts/auto_setup.py --from <task>` instead of starting again (`--continue`, `--only <task>`, `--list`).
- **Rule: no silent hangs.** The main agent watches the running task. On `STALLED:` (no output for 3 minutes) it tells the user where it is stuck and takes over, or stops and continues with `--from <task>`. Logins are never re-clicked in a loop (HTTP 429).
- **Rule: `.env` = your settings, `.setup.env` = what the setup makes.** `.env` (template `.env.example`) holds only what you set: `LINE_DISPLAY_NAME`, `LINE_CHANNEL_NAME` (empty = `LINE_DISPLAY_NAME`), `LINE_OA_*`, your own OpenRouter key and the models. The scripts write what they get or make to `.setup.env`: `LINE_CHANNEL_ID`, `LINE_CHANNEL_SECRET`, `LINE_CHANNEL_ACCESS_TOKEN`, `LINE_WEBHOOK_URL`, the Dify remote-debug Host/Port/Key, a generated OpenRouter key. A value you put in `.env` wins. Both files are git-ignored; nobody pastes these values in chat.
- **Known limits (free Dify Cloud).** Free Dify Cloud plan (Sandbox) limits met in live runs, and what the setup does: one file per knowledge request (no batch upload); about 10 knowledge requests a minute (7 s gap, wait 60 s on the limit); 50 MB vector space counted as chunks × (dims × 8 B + 3.5 KB), with a 30-minute reservation renewed by every upload, and deleted knowledge freed late. So chunks hold 2-3 products (`CHUNK_TOKENS` 1500, about 14 MB with qwen3), reset deletes all knowledge named after the shop, and on `Vector storage is estimated ...` the knowledge task deletes its own, waits 31 minutes without uploading and tries once more. Never retry that error right away.
- **Rule: status tracker.** While the setup runs, `python scripts/setup_status.py` (or `--watch`) always shows which task runs, its progress and ETA, and whether it is waiting on purpose, waiting for the user, stalled, gone or failed (with the known cause and the command to continue).
- **Rule: parallel work.** Independent work runs in parallel (sub agents or new tabs in the same Chrome) to finish sooner; steps that need an earlier result stay in order.
- **Rule: UTF-8.** All files, scripts and data use UTF-8 (`encoding="utf-8"` on every text read/write; tasks run with `PYTHONUTF8=1`).
- **Rule: Thai.** Talk to the user in Thai, except technical terms that are needed.
- **Rule: only the listed models.** The setup never uses a model that is not named in `.env` (`OPENROUTER_LLM_MODEL`, `OPENROUTER_EMBEDDING_MODEL`, `OPENROUTER_FREE_LLM_MODELS`, `OPENROUTER_FREE_EMBEDDING_MODELS`; defaults in `.env.example`). If none of them works, it stops and says so.
- Browser automation uses Google Chrome with its own profile (`%LOCALAPPDATA%\dify-linebot-cards-chrome`); cookies are saved and restored, so closing the browser does not log the user out. Dify's menus follow the language set in your Dify account (e.g. Thai): Dify itself follows the browser language, so the setup makes Dify pages (only those) use your account language, and screenshots match what you see; Chrome's own language is not changed.
- Product knowledge for the course: `python scripts/crawl_jongstit.py` writes https://dev.jongstit.com data to `docs/knowledge/jongstit/products|categories` (rebuilt each run); `company/` holds hand-written company documents.
- Remote debugging on Windows: `main.py` sets `GEVENT_RESOLVER=block` itself (and loads the Host/Port/Key from `.setup.env`); without it gevent's thread-pool resolver can crash the process with an access violation after several HTTPS requests. Linux runtimes are unaffected.
