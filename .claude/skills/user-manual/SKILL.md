---
name: user-manual
description: Create, update, review or rebuild the Thai user manual of this repo (docs/manual/README.md, its pictures in docs/manual/images/, and docs/manual/manual-th.pdf). Use it whenever the user asks to write, check ("ตรวจคู่มือ", "คู่มือเรียบร้อยไหม"), fix, refresh pictures of, or rebuild the PDF of the user manual / คู่มือผู้ใช้ / คู่มือติดตั้ง, and whenever a setup step, screen, script or .env setting changed so the manual must follow (CLAUDE.md requires that). Not for the teaching deck docs/doc.pdf (docs/slides/project/) or for README.md.
---

# Thai user manual (docs/manual)

The manual walks a non-technical shop owner from an empty computer to a LINE bot that answers with product
cards. It is read as a PDF, in Thai, often printed. Three things make it trustworthy, and every change must
keep all three:

1. **It matches the code.** Steps, task names, settings, commands and screen texts are those of the current
   scripts, not of an older run. A manual that describes a button that no longer exists is worse than none.
2. **Every step has a picture** (the user's standing request), taken from a real setup run.
3. **It leaks nothing.** No secret ever, and personal data blurred (rules in `references/picture-map.md`).

Files: `docs/manual/README.md` (source, Thai), `docs/manual/images/*.png`, `docs/manual/manual-th.pdf`
(built, committed). Builder: `scripts/build_manual_pdf.py`. Helpers of this skill: `scripts/check_manual.py`,
`scripts/blur_regions.py`, `scripts/annotate.py` (paths below are relative to this skill folder unless they start with `docs/` or
the repo's `scripts/`). `<venv python>` is `.venv\Scripts\python` on Windows, `.venv/bin/python` elsewhere.

## Pick the job

- **Review** ("ตรวจสอบคู่มือ", "เรียบร้อยไหม"): do steps 1, 2, 5, 6 and report. A question is not a request
  to edit: list the problems with the fix you propose and change files only after the user agrees (the user
  may have reasons you cannot see, e.g. a name that looks personal but is their own test account). To compare
  with a fresh build, write it to the scratchpad (`scripts/build_manual_pdf.py --out <scratchpad>/check.pdf`),
  never over the committed file.
- **Update after a code/setting change**: steps 1–6, touching only the sections the change affects.
- **Refresh pictures from a new setup run**: steps 1, 3, 4, 5, 6.
- **Write from scratch**: all steps; keep the section layout described in step 4.

## 1. Learn what is true now

Read the sources of truth before judging the manual, because the manual must follow them, not the reverse:

- `START.MD` (what the user does first, messages they see), `docs/prompts/setup.md` (the procedure and the
  "known problems" table), `.env.example` (settings a user sets), `scripts/auto_setup.py` `TASKS`
  (the 11 task ids and order), and the script of any step you describe (`line_setup.py`, `dify_setup.py`, …).
- `git log -- docs/manual scripts START.MD docs/prompts .env.example` since the manual's last commit shows
  what changed and so which sections may be stale.

## 2. Run the mechanical checks

```
<venv python> .claude/skills/user-manual/scripts/check_manual.py
```

It checks: pictures referenced exist and all files are used, PDF newer than README/images/builder (by git,
so it also works right after a clone), no `file:///` links in the PDF (a link to a project file such as
`../../START.MD` prints as this computer's folder path), TOC
matches the numbered `##` headings, every task id appears, `--from/--only` names real tasks, setting names in
backticks exist in `.env.example`/`dify_setup.py`, script paths exist, no Chinese, no key / e-mail /
`*.ai-plugin.io` URL / 32-hex value in the text. Run it before you change anything, so you know which problems
were already there. A FAIL your own change causes must be fixed. A FAIL that was already there and lies
outside the job you were given (e.g. an unblurred picture while you were asked to document a setting) is
reported with the fix you propose, not fixed on the side: the user asked for one change and reviews one
change. WARN lines need a look. Then compare the text with step 1 yourself: the script cannot tell
that a sentence describes old behaviour (e.g. a setting looked up under the wrong name).

## 3. Get pictures (only when pictures change)

Pictures come from a real run: `screenshot/setup/<run>/` with `journal.md`. When no run has the screen (e.g. a page the user visits by hand), capture it view-only from the project Chrome: join it with `browser_util.launch_chrome`, open your own tab, set the viewport to 1280x759, screenshot, close only your tab; never click save, upload or delete. `references/picture-map.md` maps
each manual picture to the snap label that produces it, the section it belongs to, what must be visible and
what to blur. Copy the chosen file over the manual's file name (keep the names: the README refers to them).
Look at every new picture before using it. If a picture you need does not exist in any run, or shows a
secret, keep the old one and tell the user which step needs a new run. Never change what the screen shows
(no edited texts, values or buttons); notes drawn on top in the house style (step 4) are welcome.

## 4. Blur, write, keep the layout

**Blur** with the helper, because guessing pixel positions takes several tries:

```
<venv python> .claude/skills/user-manual/scripts/blur_regions.py grid  docs/manual/images/X.png --out <scratchpad>/X-grid.png --crop x0,y0,x1,y1 --step 25
<venv python> .claude/skills/user-manual/scripts/blur_regions.py words docs/manual/images/X.png --box x0,y0,x1,y1
<venv python> .claude/skills/user-manual/scripts/blur_regions.py blur  docs/manual/images/X.png --box x0,y0,x1,y1 [--box ...] --preview <scratchpad>/X-check.png
```

Use the grid picture for the rough area (y of the text line), then `words` on one text line for exact edges:
it prints the x extent of each glyph, so on `https://c2nf....ai-plugin.io/` the subdomain starts at the run
after the `//` and ends before the narrow `.` run (width 1–2). Blur, then look at the preview. Blurring writes into the file,
so to move a box restore first (`git checkout -- docs/manual/images/X.png`) and blur again. Blur only the
sensitive part (for a URL, the subdomain, so `https://` and `.ai-plugin.io/` stay readable and the reader
still recognises the URL). Put grids and previews in the session scratchpad, never in the repo, and delete
them once checked.

**Annotate** pictures where a reader could miss what matters (the button the system clicks, the switch that
must be on, the value to check). The user's house style: a short Thai note in an **orange-outlined box**,
with an **orange arrow from the note to the element** it explains; optionally an orange frame around the
element. Draw it after blurring, with the helper (it lets Chrome draw the Thai text, because Pillow here
drops tone marks above vowels):

```
<venv python> .claude/skills/user-manual/scripts/annotate.py docs/manual/images/X.png \
    --box x0,y0,x1,y1 --callout "nx,ny,ข้อความสั้นๆ,tx,ty" --preview <scratchpad>/X-check.png
```

Find the element's coordinates with `grid` first (guessing misses), put the note on empty space so it hides
nothing the reader needs, keep it to one short line, and look at the preview. One or two callouts per
picture; more turns the picture into noise. The text under the picture must still make sense without them.

**Write** in plain Thai for a shop owner (technical words such as Dify, webhook, `.env` stay as they are).
Keep the existing structure, because the TOC, the PDF ids and `tests/test_prompts.py` depend on it:
`#` title, short intro with the three things the user does and the demo picture, `## สารบัญ`, then numbered
`## N. ...` sections (how it works, requirements, step 1–6, status & troubleshooting, secrets). Conventions:

- A picture is `![Thai alt text](images/name.png)` on its own line, right after the sentence that leads into
  it ("...ระบบกด **ใช้ Messaging API**:"). Button and menu names in **bold**, exactly as on the screen.
- Settings, commands, files and task ids in backticks; commands show the Windows form first.
- Never show a real key, token, secret, e-mail or endpoint URL in the text; use `sk-or-v1-xxxxxxxxxxxxxxxx`
  style placeholders.
- When behaviour changed, also update the troubleshooting table (section 9) if a symptom or fix changed:
  it mirrors the "known problems" table in `docs/prompts/setup.md` in user words.
- No Chinese anywhere (repo rule).

## 5. Build and look at every page

```
<venv python> scripts/build_manual_pdf.py
```

Then open `docs/manual/manual-th.pdf` with the Read tool (`pages` "1-20", then the rest) and look at every page, because the
checks in step 2 cannot see layout or pictures. Look for: Thai text rendering, tables not cut, each lead-in
sentence on the same page as its picture, big empty areas, pictures that are unreadable, any unblurred
personal data or secret in a picture, pictures from different OAs (different `@id` in the LINE header),
links that would not work for a reader on another computer.
Layout is controlled by the CSS in `scripts/build_manual_pdf.py` (`img` max-height, `break-after: avoid`
on the paragraph before a picture); change it there, not with blank lines in the README.

## 6. Verify and report

- Run `check_manual.py` again (it must end with `RESULT: OK`) and `<venv python> -m pytest tests -q`.
- Report to the user in Thai: what was checked, what changed (files), what is still open and why (e.g. a
  picture that needs a new setup run). Do not commit unless the user asks.
- If the change came from a setup change, CLAUDE.md asks that `docs/prompts/setup.md`, `CLAUDE.md` and
  `README.md` follow too: mention any of them that now disagree with the manual.
