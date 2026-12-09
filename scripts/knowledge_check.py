"""
Check the knowledge files on this computer BEFORE they go to Dify (task "knowledge-check").

    python scripts/knowledge_check.py            # structure + size + retrieval preview (embeddings)
    python scripts/knowledge_check.py --offline  # structure + size only (no OpenRouter call)

Dify's free plan reserves vector space for 30 minutes after every upload, so uploading, testing,
deleting and uploading again quickly hits the 50 MB limit. The files are made ready here first;
dify-knowledge uploads them once.

1. Structure: every product has a code, an https link and an https .jpg/.png picture; no title is
   repeated many times (e.g. 30 categories all called "สินค้าทั้งหมด"); recommended.md exists;
   link-only lists are not uploaded.
2. Size: chunks are cut like Dify (split on blank lines, merged up to CHUNK_TOKENS), vector space
   estimated like Dify (chunks x (dims x 8 B + 3.5 KB)); must stay under half of the 50 MB.
3. Retrieval preview: the chunks and the test questions are embedded with OPENROUTER_EMBEDDING_MODEL
   (the model in .env, the same one Dify uses); each question must find what it should (e.g.
   "มีสินค้าแนะนำไหม" -> real products with code and picture in the top results).
Exit 0 = ready to upload, 1 = fix the files first (the reasons are printed).
"""
import argparse
import hashlib
import json
import math
import os
import re
import sys
import urllib.request
from collections import Counter
from pathlib import Path
from typing import Dict, List, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dify_setup import (CHECKED, CHUNK_TOKENS, DIFY_FILES as KNOWLEDGE_DIR, chunk_tokens, files_fingerprint, ENV_FILE, KNOWLEDGE, knowledge_files, load_secrets,  # noqa: E402
                        model_lists, read_env)

VECTOR_LIMIT_MB = 50
SAFE_SHARE = 0.5           # a reset briefly counts old + new knowledge: keep one set under half
from knowledge_build import BYTES_PER_TOKEN  # noqa: E402  (one value for building and checking)
TOP_K = 8
CACHE = Path(os.environ.get("TEMP") or "/tmp") / "linebot-cards-embeddings.json"

# question, what must be in the top results: "product" = at least MIN_PRODUCTS product chunks,
# "recommended" = at least one recommended product, "company" = a company document in the top 3
TESTS: List[Tuple[str, str]] = [
    ("มีสินค้าแนะนำไหม", "recommended"),
    ("มีสินค้าแนะนำไหม", "product"),
    ("แนะนำผ้าทำเสื้อกีฬา", "product"),
    ("ผ้าฟลีซ", "product"),
    ("ผ้าทำผ้าห่ม", "product"),
    ("ขอผ้าตัวอย่างได้ไหม", "company"),
]
MIN_PRODUCTS = 3


def say(msg: str) -> None:
    print(msg, flush=True)


# ── chunks like Dify ──

def tokens(text: str) -> float:
    return len(text.encode("utf-8")) / BYTES_PER_TOKEN


def chunks(text: str, max_tokens: int = CHUNK_TOKENS) -> List[str]:
    """Split on blank lines, then merge the pieces while they fit (Dify's custom segmentation)."""
    out, cur = [], ""
    for piece in (p.strip() for p in re.split(r"\n\s*\n", text)):
        if not piece:
            continue
        joined = f"{cur}\n\n{piece}" if cur else piece
        if cur and tokens(joined) > max_tokens:
            out.append(cur)
            cur = piece
        else:
            cur = joined
    if cur:
        out.append(cur)
    return out


def all_chunks(files: List[Path]) -> List[Dict]:
    return [{"file": f.name, "dir": "company" if f.name.startswith("company-") else "products", "text": c}
            for f in files for c in chunks(f.read_text(encoding="utf-8"), chunk_tokens(f.name))]


# ── 1. structure ──

def check_structure(root: Path, files: List[Path]) -> List[str]:
    """The ready-made Dify files: every chunk complete and small enough to stay one chunk."""
    problems = []
    if "recommended.md" not in {f.name for f in files}:
        problems.append("recommended.md is missing (general questions need recommended products)")
    heads = Counter()
    for f in files:
        for block in [b for b in re.split(r"\n\s*\n", f.read_text(encoding="utf-8")) if b.strip()]:
            head = block.strip().splitlines()[0]
            heads[head] += 1
            if tokens(block) > chunk_tokens(f.name):
                problems.append(f"{f.name}: {head[:60]} is longer than {chunk_tokens(f.name)} tokens "
                                "(Dify would cut it)")
            if len(block.strip().splitlines()) < 2:
                problems.append(f"{f.name}: {head[:60]} is a one-line chunk (a title alone matches every question)")
            if f.name.startswith(("products-", "recommended")):
                if "รหัสสินค้า:" not in block:
                    problems.append(f"{f.name}: {head[:60]} has no product code")
                if not re.search(r"^ลิงก์สินค้า: https://", block, re.M):
                    problems.append(f"{f.name}: {head[:60]} has no https product link")
                img = re.search(r"^รูปสินค้า: (\S+)", block, re.M)
                if img and not re.match(r"https://\S+\.(jpe?g|png)$", img.group(1), re.I):
                    problems.append(f"{f.name}: {head[:60]} picture is not an https .jpg/.png (LINE cannot show it)")
    problems += [f"{n} chunks start with the same line {h[:60]!r} (give them their own names)"
                 for h, n in heads.items() if n >= 5]
    return problems[:30]


# ── 2. size ──

def estimate_mb(n_chunks: int, dims: int) -> float:
    return n_chunks * (dims * 8 + 3584) / 1e6


# ── 3. retrieval preview ──

def embed(texts: List[str], model: str, key: str) -> List[List[float]]:
    try:
        cache = json.loads(CACHE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cache = {}
    ids = [hashlib.sha1(f"{model}\n{t}".encode("utf-8")).hexdigest() for t in texts]
    todo = [(i, t) for i, t in zip(ids, texts) if i not in cache]
    for start in range(0, len(todo), 64):
        part = todo[start:start + 64]
        req = urllib.request.Request("https://openrouter.ai/api/v1/embeddings", method="POST",
                                     headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"},
                                     data=json.dumps({"model": model, "input": [t for _, t in part]}).encode("utf-8"))
        with urllib.request.urlopen(req, timeout=120) as r:
            data = json.loads(r.read().decode("utf-8"))["data"]
        for (i, _), d in zip(part, sorted(data, key=lambda x: x["index"])):
            cache[i] = d["embedding"]
        say(f"  embeddings {min(start + 64, len(todo))}/{len(todo)} (new; {len(texts) - len(todo)} from the cache)")
        CACHE.write_text(json.dumps(cache), encoding="utf-8")
    return [cache[i] for i in ids]


def cosine(a: List[float], b: List[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    return dot / (math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b)) or 1)


def judge(kind: str, top: List[Dict]) -> bool:
    products = [c for c in top if "รหัสสินค้า:" in c["text"]]
    if kind == "product":
        return len(products) >= MIN_PRODUCTS
    if kind == "recommended":
        return any("สินค้าแนะนำ" in c["text"] for c in products)
    if kind == "company":
        return any(c["dir"] == "company" for c in top[:3])
    return False


def tests_for(class_mode: bool) -> List[Tuple[str, str]]:
    """Test questions for the preview. In class mode the FAQ is held back for the learners, so the
    class questions (dify_setup.CLASS_QUESTIONS) are expected to miss until they upload it."""
    if not class_mode:
        return list(TESTS)
    from dify_setup import CLASS_QUESTIONS
    held = {q for q, _ in CLASS_QUESTIONS}
    return [(q, kind) for q, kind in TESTS if q not in held]


def preview(items: List[Dict], model: str, key: str,
            tests: List[Tuple[str, str]] = None) -> Tuple[List[str], int]:
    tests = list(TESTS) if tests is None else tests
    vecs = embed([c["text"] for c in items], model, key)
    questions = list(dict.fromkeys(q for q, _ in tests))
    qvecs = dict(zip(questions, embed(questions, model, key)))
    problems, ranked = [], {}
    for q in questions:
        scores = sorted(((cosine(qvecs[q], v), c) for v, c in zip(vecs, items)), key=lambda x: -x[0])
        ranked[q] = [c for _, c in scores[:TOP_K]]
        say(f"  Q: {q}")
        for s, c in scores[:5]:
            head = next((l for l in c["text"].splitlines() if l.startswith("## ")), c["text"].splitlines()[0])
            say(f"     {s:.3f} {c['file']}: {head[:70]}")
    for q, kind in tests:
        ok = judge(kind, ranked[q])
        say(f"  {'OK  ' if ok else 'FAIL'} {q!r} -> {kind}")
        if not ok:
            problems.append(f"question {q!r} does not find {kind} in the top {TOP_K}")
    return problems, len(vecs[0]) if vecs else 0


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="Check the knowledge files before they go to Dify")
    ap.add_argument("--offline", action="store_true", help="no retrieval preview (no OpenRouter call)")
    args = ap.parse_args(argv)

    from knowledge_build import SOURCE, build
    if not (SOURCE / "products" / "products.json").exists():
        print("FAIL: no crawled products: run scripts/crawl_jongstit.py first")
        return 1
    from dify_setup import CLASS_DIR, CLASS_FILE, class_mode
    counts = build(class_mode=class_mode())   # always from the latest crawl and company documents
    say("built docs/knowledge/dify/: " + ", ".join(f"{k}={v}" for k, v in counts.items()))
    files = knowledge_files()
    items = all_chunks(files)
    say(f"knowledge: {len(files)} files, about {len(items)} chunks (cut like Dify, {CHUNK_TOKENS} tokens)")
    problems = check_structure(KNOWLEDGE, files)
    say(f"1. structure: {'OK' if not problems else f'{len(problems)} problem(s)'}")
    if class_mode():     # the file the learners upload must be ready too (same chunk rule as company files)
        faq = CLASS_DIR / CLASS_FILE
        if not faq.exists():
            problems.append(f"class mode: docs/knowledge/dify/class/{CLASS_FILE} was not built "
                            "(is the FAQ document in docs/knowledge/jongstit/company/?)")
        else:
            big = [c for c in re.split(r"\n\s*\n", faq.read_text(encoding="utf-8")) if c.strip()
                   and len(c.encode("utf-8")) / BYTES_PER_TOKEN > chunk_tokens("company-")]
            say(f"class mode: {CLASS_FILE} is ready for the learners in docs/knowledge/dify/class/ (not uploaded)"
                + (f"; {len(big)} chunk(s) too long" if big else ""))
            if big:
                problems.append(f"class mode: {len(big)} chunk(s) of {CLASS_FILE} are longer than "
                                f"{chunk_tokens('company-')} tokens")

    dims = 4096
    if not args.offline:
        key = load_secrets().get("OPENROUTER_API_KEY", "")
        model = (read_env(ENV_FILE).get("OPENROUTER_EMBEDDING_MODEL") or model_lists()["PAID_EMBED"][0]).strip()
        if not key:
            print("FAIL: OPENROUTER_API_KEY is missing (run the openrouter task first)")
            return 1
        say(f"3. retrieval preview with {model} (vector search only; Dify adds keywords on top)")
        tests = tests_for(class_mode())
        skipped = len(TESTS) - len(tests)
        if skipped:
            say(f"class mode: {skipped} FAQ question(s) skipped; the learners upload the FAQ themselves")
        found, dims = preview(items, model, key, tests)
        problems += found
    mb = estimate_mb(len(items), dims)
    limit = VECTOR_LIMIT_MB * SAFE_SHARE
    say(f"2. vector space: about {mb:.1f} MB ({len(items)} chunks x {dims} dims); keep under {limit:.0f} MB")
    if mb > limit:
        problems.append(f"about {mb:.1f} MB of vector space: more than {limit:.0f} MB (half of the free plan): "
                        "fewer / larger chunks (CHUNK_TOKENS) or fewer files")
    for p in problems:
        say("   - " + p)
    stamp = KNOWLEDGE_DIR / CHECKED
    if problems:
        stamp.unlink(missing_ok=True)
        print("FAIL: fix the knowledge files first; nothing was uploaded to Dify")
        return 1
    if args.offline:
        print("DONE (offline): structure and size OK; run without --offline for the retrieval preview "
              "before uploading")
        return 0
    stamp.write_text(files_fingerprint(files) + "\n", encoding="utf-8")   # dify-knowledge uploads only these
    print("DONE: the knowledge files are ready for Dify")
    return 0


if __name__ == "__main__":
    sys.exit(main())
