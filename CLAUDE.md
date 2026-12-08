# CLAUDE.md

Dify endpoint plugin that connects a LINE Official Account to a Dify Chatflow and turns a ```cards block in the answer into LINE product cards. See README.md for the card format and settings.

## Run and test

- Python 3.12+, project `.venv` (Windows: `.venv\Scripts\python`, macOS/Linux: `.venv/bin/python`).
- Install: `<venv python> -m pip install -r requirements.txt pytest`
- Unit tests: `<venv python> -m pytest tests -q`
- Readiness check: `<venv python> scripts/readiness_check.py [--fix] [--skip-tests] [--offline] [--json]` (exit 0 = ready; never prints the key)
- Run the plugin against Dify (remote debug): `<venv python> -m main`. It runs until stopped, so start it in the background. Needs a real `.env` (Host/Port/Key from Dify > Plugins > Debug) and, on Windows, `GEVENT_RESOLVER=block`.
- Evaluate the Dify LLM prompt with a real model: `<venv python> scripts/eval_llm_prompt.py` (OpenRouter, needs `OPENROUTER_API_KEY`) or `--provider claude-cli`.

## Prompts (docs/prompts/)

- `start.md`: short prompt the user pastes into Claude Desktop (Code tab); it points to setup.md.
- `setup.md`: the main step-by-step setup and readiness procedure. Follow it when asked to set up, run or check the system.
- `dify-llm-prompt.md`: system prompt for the LLM node in Dify; must keep `{{#context#}}` and the ```cards format. `tests/test_prompts.py` checks these files against the code, so update both together.

## Rules

- Never print, copy or ask for REMOTE_INSTALL_KEY, Channel Secret or Channel Access Token in chat. Never commit `.env`.
- Endpoints: `POST /` (LINE webhook), `GET /img/<token>` (image serving), `GET|POST /setup` (sets the LINE webhook after the Channel Secret is confirmed).
- Code comments are in Traditional Chinese (upstream style); user-facing docs and prompts are in Thai.
- The executive deck source is in `docs/slides/project/`; `docs/manual.pdf` is its PDF export.
