# CLAUDE.md

Dify endpoint plugin that connects a LINE Official Account to a Dify Chatflow and turns a ```cards block in the answer into LINE product cards. See README.md for the card format and settings.

## Run and test

- Python 3.12+, project `.venv` (Windows: `.venv\Scripts\python`, macOS/Linux: `.venv/bin/python`).
- Install: `<venv python> -m pip install -r requirements.txt pytest`
- Unit tests: `<venv python> -m pytest tests -q`
- Readiness check: `<venv python> scripts/readiness_check.py [--fix] [--skip-tests] [--offline] [--json]` (exit 0 = ready; never prints the key)
- Fill `.env` from Dify: `<venv python> scripts/fetch_debug_key.py [--dify-url URL]` (needs `pip install playwright`; opens a browser, the user signs in, writes Host/Port/Key without printing the key). Never read `.env` yourself.
- Run the plugin against Dify (remote debug): `<venv python> -m main`. It runs until stopped, so start it in the background. Needs a real `.env` (Host/Port/Key from Dify > Plugins > Debug) and, on Windows, `GEVENT_RESOLVER=block`.
- Product knowledge: `<venv python> scripts/crawl_jongstit.py [--fresh] [--limit N] [--offline]` crawls https://dev.jongstit.com (the domain to use) into `docs/knowledge/jongstit/` (products, categories; articles are not collected). It rebuilds `products/` and `categories/` each run; `company/` holds Jongstit's hand-written company documents and is never touched by the script.
- Evaluate the Dify LLM prompt with a real model: `<venv python> scripts/eval_llm_prompt.py` (OpenRouter, needs `OPENROUTER_API_KEY`) or `--provider claude-cli`.

## Prompts (docs/prompts/)

- `start.md`: short prompt the user pastes into Claude Desktop (Code tab); it points to setup.md.
- `setup.md`: the main step-by-step setup and readiness procedure. Follow it when asked to set up, run or check the system.
- `dify-llm-prompt.md`: system prompt for the LLM node in Dify; must keep `{{#context#}}` and the ```cards format. `tests/test_prompts.py` checks these files against the code, so update both together.

## Rules

- Never print, copy or ask for REMOTE_INSTALL_KEY, Channel Secret or Channel Access Token in chat. Never commit `.env`.
- Every run of the master prompt (`setup.md`) is a reset: if data or settings from an earlier run exist (the crawled `docs/knowledge/jongstit/products/` and `categories/`, the Dify Knowledge base, Chatflow app, plugin, endpoint), delete them and build everything again. Only when the user explicitly says to continue from the existing system ("ทำต่อจากระบบเดิม") keep them and continue. Logins in the Chrome profile, API keys the user already has, and the hand-written company documents in `docs/knowledge/jongstit/company/` are kept.
- OpenRouter key: run `scripts/openrouter_key.py` before `scripts/dify_setup.py`. A working `OPENROUTER_API_KEY` in `.setup.env` is used as is. If there is no key (or it is empty/invalid) and OpenRouter is not signed in, the script signs up / signs in right away with Google, picking the first Gmail account in the account chooser, creates a key named `linebot-cards` and writes it to `.setup.env` (never printed). A key without credits is fine: free models are used.
- Full automatic run: `<venv python> scripts/auto_setup.py [--resume] [--dify-url URL]` runs crawl -> OpenRouter key -> Dify setup in one go. Each step checks the login first; when a platform is already signed in it goes straight on to the next step without asking. The scripts click every button themselves (Sign in, Continue with Google, first Gmail account, consent); the user only watches, except typing the Google email/password once if the Chrome profile was never signed in.
- Browser automation uses Google Chrome through `scripts/browser_util.py`: its own profile (`%LOCALAPPDATA%\dify-linebot-cards-chrome`), cookies saved and restored, so closing the browser never logs the user out. Never use or take over the user's normal Chrome profile.
- Endpoints: `POST /` (LINE webhook), `GET /img/<token>` (image serving), `GET|POST /setup` (sets the LINE webhook after the Channel Secret is confirmed).
- Code comments are in Traditional Chinese (upstream style); user-facing docs and prompts are in Thai.
- The executive deck source is in `docs/slides/project/`; `docs/manual.pdf` is its PDF export.
