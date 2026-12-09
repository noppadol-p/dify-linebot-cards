"""
Class exercise (CLASS_MODE=1 in .env): the learners upload the FAQ file into the Knowledge themselves.

    python scripts/class_check.py --open    # open the Knowledge documents page in the project Chrome, leave it open
    python scripts/class_check.py           # check the learner's upload

The automatic setup builds the FAQ to docs/knowledge/dify/class/faq.md and does not upload it. After the
setup, the learner adds it to the existing Knowledge in Dify (Add file, chunk settings: separator \\n\\n,
maximum length 600, overlap 0). This script then checks, through the signed-in Dify console:
  1. a document named like the FAQ is in the Knowledge, indexed (completed) and enabled
  2. its chunk settings (separator, maximum length)
  3. retrieval: the FAQ-only test questions find chunks of that document
Output: "DONE: ..." (exit 0) or "NOT YET: ..." (exit 3) with what is still missing, "FAIL: ..." (exit 1).
Dify is never signed in automatically: when it is signed out the script waits like the setup does.
"""
import argparse
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from dify_setup import CLASS_DIR, CLASS_FILE, CLASS_QUESTIONS, class_mode, display_name, names  # noqa: E402

FAQ_NAME = re.compile(r"faq|คำถาม", re.I)
MAX_TOKENS = 600          # what the manual tells the learners to set
TOO_LONG = 800            # above this a chunk holds several questions: a warning, not a failure


def find_faq(docs: List[dict]) -> Optional[dict]:
    """The learner's FAQ document among the Knowledge documents (newest first in Dify's list)."""
    return next((d for d in docs if FAQ_NAME.search(d.get("name") or "")), None)


def segmentation(rule: dict) -> Dict:
    """The segmentation part of a Dify process rule ({} when Dify used its automatic rule)."""
    return ((rule or {}).get("rules") or {}).get("segmentation") or {}


def judge_doc(doc: dict, rule: dict) -> Tuple[List[str], List[str]]:
    """(missing, warnings) for the uploaded FAQ document."""
    missing, warn = [], []
    status = doc.get("indexing_status")
    if status != "completed":
        missing.append(f"Dify is still indexing the FAQ (status: {status}); wait a minute and check again"
                       if status in ("waiting", "parsing", "cleaning", "splitting", "indexing")
                       else f"indexing of the FAQ did not finish (status: {status}); delete it and upload again")
    if doc.get("enabled") is False:
        missing.append("the FAQ document is disabled in Dify; turn it on")
    seg = segmentation(rule)
    if (rule or {}).get("mode") == "automatic" or not seg:
        warn.append("chunk settings were left on automatic; the exercise uses separator \\n\\n and maximum length 600")
    else:
        if seg.get("separator") not in ("\n\n", "\\n\\n"):
            warn.append(f"separator is {seg.get('separator')!r}; \\n\\n keeps one question and its answer together")
        if int(seg.get("max_tokens") or 0) > TOO_LONG:
            warn.append(f"maximum chunk length is {seg.get('max_tokens')}; about {MAX_TOKENS} keeps one question per chunk")
    if removes_urls(rule):
        warn.append("'remove all URLs and e-mail addresses' was on: the FAQ lost its links (e.g. the retail shop "
                    "taladpha.com), so the bot cannot give them; untick it next time")
    return missing, warn


def removes_urls(rule: dict) -> bool:
    """True when the upload removed URLs and e-mails (Dify ticks this pre-processing rule by default)."""
    pre = ((rule or {}).get("rules") or {}).get("pre_processing_rules") or []
    return any(r.get("id") == "remove_urls_emails" and r.get("enabled") for r in pre)


def judge_hits(records: List[dict], faq_name: str, keyword: str) -> bool:
    """True when a retrieved chunk of the FAQ document holds the expected answer word."""
    for r in records or []:
        seg = r.get("segment") or {}
        name = (seg.get("document") or {}).get("name") or ""
        if name == faq_name and keyword.lower() in (seg.get("content") or "").lower():
            return True
    return False


def check(con, kb_name: str) -> Tuple[str, List[str]]:
    """('DONE' | 'NOT YET', lines) for the Knowledge named kb_name, through a dify_console.Console."""
    data = con.get("/datasets", params={"page": 1, "limit": 100, "keyword": kb_name}).get("data", [])
    ds = next((d for d in data if d.get("name") == kb_name), None)
    if not ds:
        return "NOT YET", [f"Knowledge '{kb_name}' was not found: finish the automatic setup first"]
    docs = con.get(f"/datasets/{ds['id']}/documents", params={"page": 1, "limit": 100}).get("data", [])
    doc = find_faq(docs)
    if not doc:
        return "NOT YET", [f"no FAQ document in '{kb_name}' yet: upload docs/knowledge/dify/class/{CLASS_FILE} "
                           "(Knowledge > Add file)"]
    lines = [f"FAQ document: {doc.get('name')} ({doc.get('word_count', '?')} words)"]
    # the learner's own chunk settings are in the document detail (document_process_rule);
    # /datasets/process-rule returns the knowledge's first rule instead (seen live 2026-12-09)
    try:
        detail = con.get(f"/datasets/{ds['id']}/documents/{doc['id']}", params={"metadata": "without"})
        rule = detail.get("document_process_rule") or detail.get("dataset_process_rule") or {}
    except Exception:
        rule = {}
    missing, warn = judge_doc(doc, rule)
    lines += [f"WARN: {w}" for w in warn]
    if missing:
        return "NOT YET", lines + missing
    found = 0
    for question, keyword in CLASS_QUESTIONS:
        res = con.post(f"/datasets/{ds['id']}/hit-testing", {"query": question})
        ok = judge_hits(res.get("records", []), doc.get("name"), keyword)
        found += ok
        lines.append(f"{'OK ' if ok else 'MISS'} {question} -> {'found in the FAQ' if ok else 'FAQ chunk not retrieved'}")
    if found < len(CLASS_QUESTIONS):
        return "NOT YET", lines + [f"retrieval found the FAQ for {found}/{len(CLASS_QUESTIONS)} questions; "
                                   "check the chunk settings (one question per chunk) and that indexing finished"]
    return "DONE", lines


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="Class exercise: open the Knowledge page / check the learner's FAQ upload")
    ap.add_argument("--dify-url", default="https://cloud.dify.ai")
    ap.add_argument("--open", action="store_true", help="open the Knowledge documents page and leave it open")
    ap.add_argument("--timeout", type=int, default=600, help="seconds to wait for the Dify sign-in")
    args = ap.parse_args(argv)
    if not class_mode():
        print("NOTE: CLASS_MODE is not on in .env: the FAQ was uploaded by the setup; checking anyway")
    faq_file = CLASS_DIR / CLASS_FILE
    if args.open and not faq_file.exists():
        print(f"FAIL: {faq_file.relative_to(HERE.parent).as_posix()} is missing: run the setup with CLASS_MODE=1 "
              "(or scripts/knowledge_build.py)")
        return 1

    from playwright.sync_api import sync_playwright
    from browser_util import close_chrome, launch_chrome, live_page, save_cookies
    from dify_console import open_console

    kb = names(display_name())["kb"]
    with sync_playwright() as pw:
        ctx = launch_chrome(pw)
        try:
            con = open_console(ctx, args.dify_url, args.timeout)
            if args.open:
                data = con.get("/datasets", params={"page": 1, "limit": 100, "keyword": kb}).get("data", [])
                ds = next((d for d in data if d.get("name") == kb), None)
                url = args.dify_url.rstrip("/") + (f"/datasets/{ds['id']}/documents" if ds else "/datasets")
                live_page(ctx).goto(url, wait_until="domcontentloaded")
                save_cookies(ctx)
                print(f"OPEN: the Knowledge '{kb}' is open in Chrome (the tab stays open). Upload "
                      f"{faq_file.as_posix()} there, then run: python scripts/class_check.py")
                return 0          # the tab is left open for the learner (no close_chrome)
            state, lines = check(con, kb)
            for line in lines:
                print("  " + line)
            if state == "DONE":
                print("DONE: the FAQ is in the Knowledge and the bot can use it; ask the test questions in LINE again")
                close_chrome(ctx)
                return 0
            print("NOT YET: " + lines[-1])
            close_chrome(ctx)
            return 3
        except Exception as e:
            print(f"FAIL: {e}")
            return 1


if __name__ == "__main__":
    sys.exit(main())
