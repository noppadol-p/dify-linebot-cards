# AGENTS.md

Instructions for Codex (Codex Desktop, Codex in VS Code, Codex CLI) and other agents that read AGENTS.md.
This project is set up by prompts, the same for every tool (Claude Desktop, Claude Code in VS Code, Codex):

- [CLAUDE.md](CLAUDE.md): project facts, commands and rules. They apply to you as written (read "Claude" as "the agent").
- [START.MD](START.MD): the first prompt the user pastes. It checks `.env` and the LINE / Dify logins, then follows [docs/prompts/setup.md](docs/prompts/setup.md) (the master prompt).

## Stop points (most important)

At every stop point in the table "จุดหยุดรอผู้ใช้" of `docs/prompts/setup.md` (`MISSING:`, `WAITING: not signed in`,
`WAITING FOR USER`, Google sign-in, LINE reCAPTCHA, a running setup, `ALL TASKS DONE` (test in LINE),
`STOP FOR USER: class exercise`, `OPEN:` / `NOT YET:` of `scripts/class_check.py`):

1. Show the warning in red: a ```diff block whose lines start with `-`, in Thai, saying what the user must do and where.
2. Stop: end your turn. Run no further command or tool, start no next step, do not sleep / poll in place of stopping.
   A background `auto_setup.py` keeps running (the scripts wait for the user themselves).
3. End the message with: หากทำแล้ว ให้พิมพ์คำว่า "ทำต่อ" (step 1 of START.MD: หากใส่แล้ว ให้พิมพ์คำว่า "ทำต่อ").
4. When the user types "ทำต่อ", run the check command from that table again; go on only when it passes.

## Must never

- Read `.env` or `.setup.env`, or print / ask for keys, Channel Secret, Channel Access Token in chat.
- Drive the browser yourself for the setup steps: run the project scripts (`scripts/auto_setup.py` etc.).
- Sign in to Dify or LINE for the user, or upload the class FAQ file for the learners.
- Commit unless the user asks. Talk to the user in Thai.
