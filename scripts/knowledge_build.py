"""
Build the files that go to Dify, ready-made, in docs/knowledge/dify/ (kept in the project).

    python scripts/knowledge_build.py

Source: the crawl (docs/knowledge/jongstit/products/products.json) and the hand-written company
documents (docs/knowledge/jongstit/company/*.md). Dify's segmentation splits on blank lines, so here
one block between blank lines = one chunk in Dify, complete on its own:
  - products-<fabric>.md : one product per chunk; the first line says what it is
                           ("สินค้า: <name> | รหัส <code> | ชนิดผ้า: ...") and code, specs, use,
                           link and picture follow, with no blank line inside
  - recommended.md       : a few products with a picture from every fabric type, marked
                           "สินค้าแนะนำ" (for general questions like "มีสินค้าแนะนำไหม")
  - company-<name>.md    : one question/answer (or paragraph) per chunk, with its document and section
  - class/faq.md         : only in class mode (CLASS_MODE=1 in .env): the FAQ document, built the same way
                           but in a sub-folder, so it is not uploaded; the learners upload it themselves
No file header or link-only list is written: such chunks match every question and carry no product.
scripts/knowledge_check.py checks these files before anything is uploaded.
"""
import json
import re
import shutil
import sys
from pathlib import Path
from typing import Dict, List

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "docs" / "knowledge" / "jongstit"
OUT = ROOT / "docs" / "knowledge" / "dify"
RECOMMENDED_PER_TYPE = 3
BYTES_PER_TOKEN = 1.5       # Thai UTF-8 bytes per GPT-2 token (Dify counts with GPT-2): measured 1.59
COMPANY_CHUNK_TOKENS = 600  # same as dify_setup.COMPANY_CHUNK_TOKENS
SKIP_SPECS = {"ประเภทผ้า"}           # repeated in "ชนิดผ้า"


def one_block(lines: List[str]) -> str:
    """Lines of one chunk: no empty line inside (an empty line would split the chunk in Dify)."""
    return "\n".join(l.rstrip() for l in lines if l and l.strip())


def product_chunk(p: Dict, recommended: bool = False) -> str:
    types = ", ".join(p.get("fabric_types") or []) or "อื่น ๆ"
    head = f"สินค้า: {p['name']} | รหัส {p['code']} | ชนิดผ้า: {types}"
    if recommended:
        head = f"สินค้าแนะนำ (สินค้าเด่น แนะนำลูกค้า): {p['name']} | รหัส {p['code']} | ชนิดผ้า: {types}"
    lines = [head, f"รหัสสินค้า: {p['code']}", f"ชื่อสินค้า: {p['name']}"]
    lines += [f"{k}: {v}" for k, v in (p.get("specs") or {}).items() if k not in SKIP_SPECS]
    if p.get("categories"):
        lines.append("หมวดสินค้า: " + ", ".join(p["categories"]))
    if p.get("applications"):
        lines.append("เหมาะสำหรับ: " + ", ".join(a.replace("ผ้าสำหรับทำ ", "") for a in p["applications"]))
    if p.get("description"):
        lines.append("รายละเอียด: " + " ".join(p["description"].split()))
    lines.append(f"ลิงก์สินค้า: {p['url']}")
    if p.get("image"):
        lines.append(f"รูปสินค้า: {p['image']}")
    return one_block(lines)


def company_chunks(path: Path) -> List[str]:
    """One chunk per question/answer or paragraph, prefixed with '<document> > <section>'."""
    text = path.read_text(encoding="utf-8")
    title = (re.search(r"^# (.+)$", text, re.M) or [None, path.stem])[1].strip()
    out = []
    for part in re.split(r"(?=^## )", text, flags=re.M):
        section = (re.match(r"## (.+)", part) or [None, ""])[1].strip()
        body = re.sub(r"^#{1,2} .+$", "", part, flags=re.M)
        # a question in bold starts a new piece; other blank lines only separate paragraphs of one piece
        pieces, cur = [], []
        for para in [p.strip() for p in re.split(r"\n\s*\n", body) if p.strip()]:
            if para.startswith("**") and cur:
                pieces.append(cur)
                cur = []
            cur.append(para)
        if cur:
            pieces.append(cur)
        where = f"{title} > {section}" if section else title
        for p in pieces:
            lines = "\n".join(p).splitlines()
            # "**question**" alone, or "**question** answer" on one line
            q = re.match(r"\*\*(.+?)\*\*\s*(.*)$", lines[0].strip())
            if q:        # the question goes into the first line: "<document> > <section> > <question>"
                out.append(one_block([f"{where} > {q.group(1).strip()}", q.group(2)] + lines[1:]))
            else:
                out.append(one_block([where] + lines))
    return out


def tokens(text: str) -> float:
    return len(text.encode("utf-8")) / BYTES_PER_TOKEN


def fit(block: str, max_tokens: int) -> List[str]:
    """A block longer than Dify's chunk size is split here at line ends, every part keeping the
    first line (where it comes from), instead of Dify cutting it and losing that line."""
    if tokens(block) <= max_tokens:
        return [block]
    head, *lines = block.splitlines()
    parts, cur = [], []
    for line in lines:
        if cur and tokens("\n".join([head] + cur + [line])) > max_tokens:
            parts.append(cur)
            cur = []
        cur.append(line)
    parts.append(cur)
    return [one_block([head if i == 0 else f"{head} (ต่อ {i + 1})"] + part) for i, part in enumerate(parts)]


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "other"


CLASS_SOURCE = "คำถามที่พบบ่อย.md"  # same as dify_setup.CLASS_SOURCE / CLASS_DIR / CLASS_FILE
CLASS_DIR, CLASS_FILE = "class", "faq.md"


def company_text(doc: Path) -> str:
    return "\n\n".join(c for block in company_chunks(doc) for c in fit(block, COMPANY_CHUNK_TOKENS - 50)) + "\n"


def build(source: Path = SOURCE, out: Path = OUT, class_mode: bool = False) -> Dict[str, int]:
    products = json.loads((source / "products" / "products.json").read_text(encoding="utf-8"))
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    groups: Dict[str, List[Dict]] = {}
    for p in sorted(products, key=lambda x: x["code"]):
        groups.setdefault(p.get("fabric_slug") or "other", []).append(p)
    picks = []
    for key, items in sorted(groups.items()):
        (out / f"products-{slug(key)}.md").write_text(
            "\n\n".join(product_chunk(p) for p in items) + "\n", encoding="utf-8")
        picks += [p for p in items if p.get("image")][:RECOMMENDED_PER_TYPE]
    (out / "recommended.md").write_text("\n\n".join(product_chunk(p, True) for p in picks) + "\n", encoding="utf-8")
    company = sorted((source / "company").glob("*.md"))
    held = [d for d in company if class_mode and d.name == CLASS_SOURCE]
    for doc in held:                 # class mode: left for the learners, outside the upload set
        (out / CLASS_DIR).mkdir()
        (out / CLASS_DIR / CLASS_FILE).write_text(company_text(doc), encoding="utf-8")
    company = [d for d in company if d not in held]
    for i, doc in enumerate(company, 1):
        (out / f"company-{i:02d}-{slug(doc.stem) if slug(doc.stem) != 'other' else 'doc'}.md").write_text(
            company_text(doc), encoding="utf-8")
    (out / "README.txt").write_text(
        "ไฟล์ใน docs/knowledge/dify/ สร้างโดย scripts/knowledge_build.py จากข้อมูลที่ crawl และเอกสารบริษัท\n"
        "ห้ามแก้ไฟล์ในโฟลเดอร์นี้เอง: แก้ที่ docs/knowledge/jongstit/ แล้วรัน knowledge_build.py + knowledge_check.py\n"
        "1 ช่วงระหว่างบรรทัดว่าง = 1 chunk ใน Dify\n", encoding="utf-8")
    counts = {"products": len(products), "product_files": len(groups), "recommended": len(picks),
              "company_files": len(company)}
    if held:
        counts["class_files"] = len(held)
    return counts


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if not (SOURCE / "products" / "products.json").exists():
        print("FAIL: no crawled products: run scripts/crawl_jongstit.py first")
        return 1
    from dify_setup import class_mode
    counts = build(class_mode=class_mode())
    print("OK: Dify files ready in docs/knowledge/dify/: " + ", ".join(f"{k}={v}" for k, v in counts.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
