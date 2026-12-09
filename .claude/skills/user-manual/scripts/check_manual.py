"""
Mechanical checks of the Thai user manual (docs/manual/README.md, images/, manual-th.pdf).

    <venv python> .claude/skills/user-manual/scripts/check_manual.py [--root .] [--json]

Prints one line per check (PASS / WARN / FAIL) and exits 1 when any check FAILs.
It covers what a script can see; the page-by-page look at the PDF and the pictures is still done by eye.
Never prints secrets: lines that look like a key are reported by line number only.
"""
import argparse
import json
import re
import sys
from pathlib import Path

PLACEHOLDER = re.compile(r"x{8,}", re.I)
# CJK ideographs, built from code points so this file itself holds no such character or escape
CJK = re.compile("[%s-%s%s-%s]" % (chr(0x4E00), chr(0x9FFF), chr(0x3400), chr(0x4DBF)))


def load_tasks(root: Path):
    """Task ids from scripts/auto_setup.py TASKS (read as text, so nothing is imported or run)."""
    text = (root / "scripts" / "auto_setup.py").read_text(encoding="utf-8")
    block = text.split("TASKS", 1)[1].split("]\n", 1)[0] if "TASKS" in text else ""
    return re.findall(r'^\s*\("([a-z][\w-]*)",', block, re.M)


def env_keys(root: Path):
    keys = set()
    for name in (".env.example",):
        p = root / name
        if p.exists():
            for line in p.read_text(encoding="utf-8").splitlines():
                m = re.match(r"\s*#?\s*([A-Z][A-Z0-9_]+)\s*[=:]", line)
                if m:
                    keys.add(m.group(1))
    text = (root / "scripts" / "dify_setup.py").read_text(encoding="utf-8")
    keys.update(re.findall(r'"([A-Z][A-Z0-9_]{3,})"', text))
    return keys


def git_fresh(root: Path, pdf: Path, sources):
    """(ok, detail) from git, or None when git cannot tell (not a repo, git missing)."""
    import subprocess

    def git(*args):
        r = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, encoding="utf-8")
        if r.returncode:
            raise RuntimeError(r.stderr)
        return r.stdout

    try:
        rel = lambda p: p.resolve().relative_to(root.resolve()).as_posix()
        dirty = {l[3:].strip().strip('"') for l in git("status", "--porcelain", "--untracked-files=all").splitlines()}
        src_dirty = [rel(s) for s in sources if rel(s) in dirty]
        if src_dirty:
            if rel(pdf) in dirty and pdf.stat().st_mtime >= max(s.stat().st_mtime for s in sources if rel(s) in dirty):
                return True, "PDF rebuilt after the uncommitted source changes"
            return False, f"uncommitted changes in {src_dirty[:3]}... but the PDF was not rebuilt after them"
        if rel(pdf) in dirty:
            return True, "PDF rebuilt (uncommitted), sources unchanged"

        def last(p):
            out = git("log", "-1", "--format=%ct", "--", rel(p)).strip()
            return int(out) if out else 0
        newest = max(last(s) for s in sources)
        ok = last(pdf) >= newest
        return ok, "PDF committed with or after its sources" if ok else "a source was committed after the PDF: rebuild"
    except Exception:
        return None


def run(root: Path):
    manual = root / "docs" / "manual"
    readme = manual / "README.md"
    images = manual / "images"
    pdf = manual / "manual-th.pdf"
    out = []

    def add(status, name, detail):
        out.append({"status": status, "check": name, "detail": detail})

    text = readme.read_text(encoding="utf-8")
    lines = text.splitlines()

    # pictures: every reference exists, every file is used
    refs = re.findall(r"!\[[^\]]*\]\((images/[^)\s]+)\)", text)
    missing = [r for r in refs if not (manual / r).exists()]
    files = sorted(p.name for p in images.glob("*.png")) if images.exists() else []
    unused = [f for f in files if f"images/{f}" not in refs]
    add("FAIL" if missing else "PASS", "pictures-exist", f"missing: {missing}" if missing else f"{len(refs)} referenced")
    add("WARN" if unused else "PASS", "pictures-used", f"unused files: {unused}" if unused else "all files used")
    no_alt = [r for r in re.findall(r"!\[([^\]]*)\]\(images/", text) if not r.strip()]
    add("WARN" if no_alt else "PASS", "pictures-alt-text", f"{len(no_alt)} picture(s) without Thai alt text" if no_alt else "ok")

    # PDF is newer than its sources. Git decides when it can (file times are meaningless after a clone or
    # checkout): an uncommitted source change needs an uncommitted PDF; else the PDF's last commit must not be
    # older than its sources' last commit. File times are only the fallback outside git.
    sources = [readme, root / "scripts" / "build_manual_pdf.py"] + [manual / r for r in refs if (manual / r).exists()]
    verdict = git_fresh(root, pdf, sources) if pdf.exists() else None
    if not pdf.exists():
        add("FAIL", "pdf-fresh", "manual-th.pdf missing: run scripts/build_manual_pdf.py")
    elif verdict is not None:
        add("PASS" if verdict[0] else "FAIL", "pdf-fresh", verdict[1])
    else:
        newest = max([readme.stat().st_mtime] + [(manual / r).stat().st_mtime for r in refs if (manual / r).exists()])
        builder = root / "scripts" / "build_manual_pdf.py"
        if builder.exists():
            newest = max(newest, builder.stat().st_mtime)
        add("FAIL" if pdf.stat().st_mtime < newest else "PASS", "pdf-fresh",
            "PDF is older than README/images/builder: rebuild" if pdf.stat().st_mtime < newest else "PDF newer than sources")

    # links: a link to a project file prints as file:///<this computer's folder> in the PDF
    if pdf.exists():
        local = sorted({m.decode("utf-8", "replace") for m in re.findall(rb"file:///[^)>\s]{1,120}", pdf.read_bytes())})
        add("FAIL" if local else "PASS", "pdf-local-links",
            f"PDF links to local paths (opens nowhere else, shows the folder): {local}" if local else "no file:/// links")

    # table of contents matches the numbered ## headings
    heads = re.findall(r"^## (\d+)\. (.+)$", text, re.M)
    toc = re.findall(r"^\d+\. \[([^\]]+)\]\(#[^)]+\)", text, re.M)
    names = [h[1].strip() for h in heads]
    nums = [int(h[0]) for h in heads]
    ok = names == [t.strip() for t in toc] and nums == list(range(1, len(nums) + 1))
    add("PASS" if ok else "FAIL", "toc", f"{len(heads)} sections" if ok else f"TOC {toc} vs headings {names}")

    # every setup task is named in the manual, and no unknown task ids
    tasks = load_tasks(root)
    absent = [t for t in tasks if not re.search(rf"(?<![\w-]){re.escape(t)}(?![\w-])", text)]
    add("FAIL" if absent else "PASS", "tasks", f"not in manual: {absent}" if absent else f"all {len(tasks)} tasks named")
    named = set(re.findall(r"--(?:from|only)\s+([a-z][\w-]*)", text))
    unknown = sorted(named - set(tasks))
    add("FAIL" if unknown else "PASS", "task-commands", f"unknown task in --from/--only: {unknown}" if unknown else "ok")

    # .env / setting names in backticks exist in the code
    known = env_keys(root)
    used = set(re.findall(r"`([A-Z][A-Z0-9]+_[A-Z0-9_]+)`", text))
    stray = sorted(u for u in used if u not in known)
    add("WARN" if stray else "PASS", "setting-names", f"not found in .env.example/dify_setup.py: {stray}" if stray else f"{len(used)} names ok")

    # scripts and files the manual tells the user to run or open exist
    paths = set(re.findall(r"scripts[\\/][\w.-]+\.py", text))
    gone = sorted(p for p in paths if not (root / p.replace("\\", "/")).exists())
    add("FAIL" if gone else "PASS", "script-paths", f"missing: {gone}" if gone else f"{len(paths)} ok")

    # no Chinese (repo rule)
    cjk = [i + 1 for i, l in enumerate(lines) if CJK.search(l)]
    add("FAIL" if cjk else "PASS", "no-chinese", f"lines {cjk}" if cjk else "ok")

    # secrets / personal data in the text (reported by line number only)
    leaks = []
    for i, l in enumerate(lines, 1):
        if re.search(r"sk-or-v1-[A-Za-z0-9]{8,}", l) and not PLACEHOLDER.search(l):
            leaks.append(f"{i}: OpenRouter key")
        if re.search(r"https?://[a-z0-9]{8,}\.ai-plugin\.io", l):
            leaks.append(f"{i}: endpoint/webhook URL")
        if re.search(r"[\w.+-]+@[A-Za-z][\w-]*\.[A-Za-z]{2,}", l) and "noreply" not in l:
            leaks.append(f"{i}: e-mail address")
        if re.search(r"\b[0-9a-f]{32}\b", l):
            leaks.append(f"{i}: 32-hex value (channel secret?)")
    add("FAIL" if leaks else "PASS", "no-secrets-in-text", "; ".join(leaks) if leaks else "ok")
    return out


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="Check docs/manual")
    here = Path.cwd()
    default_root = here if (here / "docs" / "manual" / "README.md").exists() else Path(__file__).resolve().parents[4]
    ap.add_argument("--root", type=Path, default=default_root, help="repo root (default: the current folder if it "
                    "holds docs/manual, else the repo this skill is in)")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    results = run(args.root.resolve())
    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=1))
    else:
        for r in results:
            print(f"[{r['status']}] {r['check']}: {r['detail']}")
        fails = sum(r["status"] == "FAIL" for r in results)
        print("RESULT:", "FAIL" if fails else "OK", f"({fails} failed)")
    return 1 if any(r["status"] == "FAIL" for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
