"""
Crawl the jongstit website (Thai pages, https://dev.jongstit.com by default) into docs/knowledge/jongstit/,
sorted by kind of data, ready to upload to a Dify Knowledge base and to use as
course material.

    python scripts/crawl_jongstit.py                 # full crawl (about 10 minutes)
    python scripts/crawl_jongstit.py --limit 20      # quick sample
    python scripts/crawl_jongstit.py --offline       # rebuild the files from the cache only

robots.txt allows everything; the script still waits between requests and caches
pages in the temp folder (--fresh clears that cache too).
Every run deletes the old docs/knowledge/jongstit/ first, so no stale data is left.
Standard library only.
"""
import argparse
import csv
import html
import json
import os
import re
import shutil
import sys
import time
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass, field
from datetime import date
from html.parser import HTMLParser
from pathlib import Path
from typing import Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "knowledge" / "jongstit"
SITE = "https://dev.jongstit.com"   # the domain to use (sitemaps there list an internal host)
LANG = "th"
UA = "Mozilla/5.0 (compatible; dify-linebot-cards course crawler)"
CACHE = Path(os.environ.get("TEMP") or "/tmp") / "jongstit-crawl-cache"
NOT_A_CATEGORY = {"สินค้าทั้งหมด"}   # "all products" page: not a real category
SITEMAPS = ("products", "category", "enduse", "shops", "blogs")


# ── fetching ─────────────────────────────────────

def to_lang(url: str) -> str:
    """Sitemaps list /en/ pages (sometimes on an internal host); use SITE and the Thai path /th/."""
    path = re.sub(r"^https?://[^/]+", "", url)
    return SITE + re.sub(r"^/en(/|$)", rf"/{LANG}\1", path)


def safe_url(url: str) -> str:
    """Percent-encode Thai letters and spaces so the URL is valid in LINE cards."""
    parts = urllib.parse.urlsplit(html.unescape(url))
    path = urllib.parse.quote(urllib.parse.unquote(parts.path), safe="/+-._~")
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, path, parts.query, ""))


class Fetcher:
    def __init__(self, delay: float, offline: bool):
        self.delay, self.offline, self.last = delay, offline, 0.0
        CACHE.mkdir(parents=True, exist_ok=True)

    def get(self, url: str) -> Optional[str]:
        name = re.sub(r"[^\w.-]", "_", urllib.parse.unquote(url.split("://", 1)[-1]))[:180]
        path = CACHE / name
        if path.exists():
            return path.read_text(encoding="utf-8")
        if self.offline:
            return None
        wait = self.delay - (time.time() - self.last)
        if wait > 0:
            time.sleep(wait)
        self.last = time.time()
        req = urllib.request.Request(safe_url(url), headers={"User-Agent": UA, "Accept-Language": "th"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                text = r.read().decode("utf-8", errors="replace")
        except Exception as e:
            print(f"  skip {url}: {e}", file=sys.stderr)
            return None
        path.write_text(text, encoding="utf-8")
        return text


def sitemap_urls(fetcher: Fetcher, name: str) -> List[str]:
    xml = fetcher.get(f"{SITE}/en/sitemaps/{name}.xml") or ""
    return [to_lang(html.unescape(u)) for u in re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", xml)]


# ── html → text ──────────────────────────────────

class _Text(HTMLParser):
    """Turn a piece of HTML into simple Markdown: headings, list items, table rows, paragraphs."""
    BLOCK = {"p", "div", "br", "tr", "ul", "ol", "table", "figure", "hr", "section"}
    SKIP = {"script", "style", "svg", "noscript", "button", "form"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.cells = [], None
        self.skipping = []          # stack of open tags inside a skipped element

    def handle_starttag(self, tag, attrs):
        if self.skipping:
            if tag == self.skipping[-1]:
                self.skipping.append(tag)
            return
        if tag in self.SKIP or "toc_container" in (dict(attrs).get("class") or ""):
            self.skipping.append(tag)
            return
        if tag == "tr":
            self.cells = []
        elif tag in ("td", "th") and self.cells is not None:
            self.cells.append("")
        elif self.cells is not None:
            return                  # inside a table row: keep the row on one line
        elif tag in ("h1", "h2", "h3", "h4"):
            self.out.append("\n\n" + "#" * max(2, int(tag[1])) + " ")
        elif tag == "li":
            self.out.append("\n- ")
        elif tag in self.BLOCK:
            self.out.append("\n")

    def handle_endtag(self, tag):
        if self.skipping:
            if tag == self.skipping[-1]:
                self.skipping.pop()
            return
        if tag == "tr" and self.cells is not None:
            row = [re.sub(r"\s+", " ", c).strip() for c in self.cells]
            if any(row):
                self.out.append("\n| " + " | ".join(row) + " |")
            self.cells = None
        elif self.cells is None and tag in ("h1", "h2", "h3", "h4", "p"):
            self.out.append("\n")

    def handle_data(self, data):
        if self.skipping:
            return
        if self.cells:
            self.cells[-1] += data
        elif self.cells is None:
            self.out.append(data)

    def text(self) -> str:
        t = "".join(self.out).replace("​", "").replace("﻿", "")
        t = re.sub(r"[ \t\xa0]+", " ", t)
        t = re.sub(r" *\n *", "\n", t)
        t = re.sub(r"\n-+\n", "\n", t)                 # "-----" separators in FAQ
        t = re.sub(r"\n- \n", "\n", t)
        return re.sub(r"\n{3,}", "\n\n", t).strip()


def html_to_text(fragment: str) -> str:
    p = _Text()
    p.feed(fragment or "")
    return p.text()


def element(page: str, cls: str, tag: str = "div") -> str:
    """Inner HTML of the first <tag class="cls"> (handles nesting of the same tag)."""
    m = re.search(rf'<{tag}\b[^>]*class="{re.escape(cls)}"[^>]*>', page)
    if not m:
        return ""
    depth, pos = 1, m.end()
    tag_re = re.compile(rf"<(/?){tag}\b[^>]*>", re.I)
    for t in tag_re.finditer(page, pos):
        depth += -1 if t.group(1) else 1
        if depth == 0:
            return page[pos:t.start()]
    return page[pos:]


def clean(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


# ── parsers ──────────────────────────────────────

@dataclass
class Product:
    code: str
    name: str
    url: str
    image: str = ""
    description: str = ""
    specs: Dict[str, str] = field(default_factory=dict)
    fabric_types: List[str] = field(default_factory=list)
    fabric_slug: str = ""
    categories: List[str] = field(default_factory=list)   # every category page that lists the product
    applications: List[str] = field(default_factory=list)

    @property
    def gsm(self) -> str:
        m = re.search(r"(\d+(?:\.\d+)?)\s*(?:GSM|Kg)", self.specs.get("น้ำหนักผ้า", ""), re.I)
        return f"{m.group(1)} gsm" if m else ""


def parse_product(page: str, url: str) -> Optional[Product]:
    title = clean(element(page, "pinfo").split("</h1>")[0]) if "pinfo" in page else ""
    title = title or clean((re.search(r"<h1[^>]*>(.*?)</h1>", page, re.S) or [None, ""])[1])
    if not title:
        return None
    name, _, code = title.partition("|")
    specs = {clean(k): clean(v) for k, v in re.findall(r"<li><label>(.*?)</label><span>(.*?)</span>", page, re.S)}
    code = specs.pop("รหัสสินค้า", "") or code.strip()
    if not code:   # some titles are "<name> <CODE>" with no "|" and no code row
        m = re.match(r"^(.*\S)\s+([A-Z0-9][A-Z0-9-]{3,})$", name.strip())
        if m and re.search(r"\d", m.group(2)):
            name, code = m.group(1), m.group(2)
    if "น้ำหนักผ้า" in specs:   # the site sometimes writes "Kg" for the fabric weight; it is GSM
        specs["น้ำหนักผ้า"] = re.sub(r"(\d)\s*Kg\b", r"\1 GSM", specs["น้ำหนักผ้า"])
    # LINE cards need JPG/PNG: the og:image is also served as a real JPEG when .webp becomes .jpg
    og = re.search(r'<meta property="og:image" content="([^"]+)"', page)
    img = re.sub(r"\.webp$", ".jpg", og.group(1)) if og else ""
    tags = element(page, "tag_bytype")
    links = re.findall(r'<a href="([^"]+)"[^>]*>(.*?)</a>', tags, re.S)
    fabric = [(h, clean(t)) for h, t in links if "/fabric/" in h and "/fabric/app/" not in h]
    return Product(
        code=code.strip(), name=name.strip(), url=safe_url(url),
        image=safe_url(urllib.parse.urljoin(SITE, img)) if img else "",
        description=clean(element(page, "sort", "p")),
        specs={k: v for k, v in specs.items() if v},
        fabric_types=[t for _, t in fabric],
        fabric_slug=fabric[0][0].rstrip("/").rsplit("/", 1)[-1] if fabric else "",
        applications=[clean(t) for h, t in links if "/fabric/app/" in h],
    )


def parse_category(page: str, url: str) -> Optional[dict]:
    cap = re.search(r"<figcaption>(.*?)</figcaption>", page, re.S)
    h1 = re.search(r"<h1[^>]*>(.*?)</h1>", page, re.S)
    if not (cap or h1):
        return None
    title = clean((cap and re.search(r"<h1[^>]*>(.*?)</h1>", cap.group(1), re.S) or h1).group(1))
    intro = clean(" ".join(re.findall(r"<p[^>]*>(.*?)</p>", cap.group(1), re.S))) if cap else ""
    count = re.search(r"ผลลัพธ์\s*<b>\s*:\s*(\d+)", page)
    total = re.search(r'data-total="(\d+)"', page)
    items = int(count.group(1)) if count else (int(total.group(1)) if total else None)
    return {"title": title, "url": safe_url(url), "intro": intro, "items": items,
            "products": product_slugs(page)}


def product_slugs(page: str) -> List[str]:
    """Product links on a category page, in page order (the path after /product/)."""
    return list(dict.fromkeys(urllib.parse.unquote(s) for s in re.findall(r'href="/\w+/product/([^"?#]+)', page)))


def product_slug(url: str) -> str:
    return urllib.parse.unquote(url.split("/product/", 1)[-1])


def parse_blog(page: str, url: str) -> Optional[dict]:
    art = element(page, "article")
    h1 = re.search(r"<h1[^>]*>(.*?)</h1>", art, re.S)
    if not h1:
        return None
    created = re.search(r'<span class="created">(.*?)</span>', art)
    cat = re.search(r'href="/\w+/blog/cate/[^"]*"[^>]*><span[^>]*>(.*?)</span>', art)
    body = html_to_text(element(art, "desc") + "\n" + element(art, "detail"))
    return {"title": clean(h1.group(1)), "url": safe_url(url), "date": clean(created.group(1)) if created else "",
            "category": clean(cat.group(1)) if cat else "", "body": body}


def parse_contact(page: str) -> Dict[str, str]:
    """Footer contact block on every page: Group / Email / WhatsApp / Tel / Line ID."""
    text = clean(page[page.rfind("SHARE THIS"):] if "SHARE THIS" in page else page)
    out = {}
    for label in ("Group", "Email", "WhatsApp", "Tel", "Line ID"):
        m = re.search(rf"{label}\s*:\s*(.+?)(?=\s(?:Group|Email|WhatsApp|Tel|Line ID|Related Products)\s*:?|$)", text)
        if m:
            out[label] = m.group(1).strip(" ,")
    return out


# ── writers ──────────────────────────────────────

def slug(text: str) -> str:
    """ASCII file name (Thai vowel marks do not survive a simple \\w slug)."""
    s = re.sub(r"[^a-z0-9]+", "-", urllib.parse.unquote(text).lower()).strip("-")
    return s or "other"


def product_block(p: Product) -> str:
    lines = [f"## {p.name} | {p.code}", f"รหัสสินค้า: {p.code}", f"ชื่อสินค้า: {p.name}"]
    lines += [f"{k}: {v}" for k, v in p.specs.items()]
    if p.fabric_types:
        lines.append("ชนิดผ้า: " + ", ".join(p.fabric_types))
    if p.categories:
        lines.append("หมวดสินค้า: " + ", ".join(p.categories))
    if p.applications:
        lines.append("เหมาะสำหรับ: " + ", ".join(a.replace("ผ้าสำหรับทำ ", "") for a in p.applications))
    if p.description:
        lines.append("รายละเอียด: " + p.description)
    lines.append(f"ลิงก์สินค้า: {p.url}")
    if p.image:
        lines.append(f"รูปสินค้า: {p.image}")
    return "\n".join(lines)


def write_all(products: List[Product], fabric: List[dict], apps: List[dict], brands: List[dict],
              blogs: List[dict], contact: Dict[str, str]) -> Dict[str, int]:
    today = date.today().isoformat()
    src = f"ที่มา: {SITE}/{LANG} (ดึงข้อมูลเมื่อ {today})"
    if OUT.exists():            # clear the previous crawl completely, then write fresh files
        shutil.rmtree(OUT)
    for sub in ("products", "categories", "articles", "company"):
        (OUT / sub).mkdir(parents=True, exist_ok=True)

    # products: one Markdown file per fabric type (for Dify) + CSV/JSON (for scripts and Excel)
    groups: Dict[str, List[Product]] = {}
    for p in products:
        groups.setdefault(p.fabric_slug or "other", []).append(p)
    for key, items in sorted(groups.items()):
        name = items[0].fabric_types[0] if items[0].fabric_types else "อื่น ๆ"
        body = "\n\n".join(product_block(p) for p in sorted(items, key=lambda x: x.code))
        (OUT / "products" / f"{slug(key)}.md").write_text(
            f"# สินค้า: {name}\n\n{src} จำนวน {len(items)} รายการ\n\n{body}\n", encoding="utf-8")
    spec_keys = sorted({k for p in products for k in p.specs})
    with open(OUT / "products" / "products.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["code", "name", "gsm", *spec_keys, "fabric_types", "applications", "url", "image", "description"])
        for p in sorted(products, key=lambda x: x.code):
            w.writerow([p.code, p.name, p.gsm, *[p.specs.get(k, "") for k in spec_keys],
                        "; ".join(p.fabric_types), "; ".join(p.applications), p.url, p.image, p.description])
    (OUT / "products" / "products.json").write_text(
        json.dumps([{**asdict(p), "gsm": p.gsm} for p in sorted(products, key=lambda x: x.code)],
                   ensure_ascii=False, indent=1), encoding="utf-8")

    def cat_file(fname, title, rows):
        parts = [f"## {r['title']}\n" + (f"{r['intro']}\n" if r["intro"] else "")
                 + (f"จำนวนสินค้า: {r['items']} รายการ\n" if r["items"] else "") + f"ลิงก์: {r['url']}"
                 for r in rows]
        (OUT / "categories" / fname).write_text(f"# {title}\n\n{src}\n\n" + "\n\n".join(parts) + "\n", encoding="utf-8")

    cat_file("fabric-types.md", "ชนิดผ้า (หมวดสินค้าตามชนิดผ้า)", fabric)
    cat_file("applications.md", "การใช้งาน (ผ้าสำหรับทำอะไร)", apps)
    cat_file("brands.md", "กลุ่มแบรนด์ในเครือ", brands)

    for b in blogs:
        (OUT / "articles" / f"{slug(b['url'].rsplit('/', 1)[-1])}.md").write_text(
            f"# {b['title']}\n\nหมวด: {b['category']}  วันที่: {b['date']}\nลิงก์: {b['url']}\n\n{b['body']}\n",
            encoding="utf-8")

    contact_lines = "\n".join(f"- {k}: {v}" for k, v in contact.items())
    (OUT / "company" / "contact.md").write_text(
        "# ติดต่อและสั่งซื้อ บริษัท จงสถิตย์ จำกัด\n\n"
        f"{src}\n\n## ช่องทางติดต่อ\n{contact_lines}\n- เว็บไซต์: {SITE}/{LANG}\n\n"
        "## ขอตัวอย่าง / สอบถามราคา\n"
        "ทุกหน้าสินค้ามีปุ่ม \"ขอตัวอย่าง / สอบถามราคา\" บนเว็บไซต์ ราคาไม่ได้แสดงบนเว็บไซต์ "
        "ให้ลูกค้าสอบถามราคาผ่านช่องทางติดต่อด้านบน\n", encoding="utf-8")
    product_files = "\n".join(f"  - `{slug(k)}.md` {v[0].fabric_types[0] if v[0].fabric_types else 'อื่น ๆ'} "
                              f"({len(v)} รายการ)" for k, v in sorted(groups.items()))
    (OUT / "README.md").write_text(f"""# ข้อมูลสินค้าและความรู้ จงสถิตย์ (master file)

{src}
สร้างอัตโนมัติด้วย `python scripts/crawl_jongstit.py` ห้ามแก้ไฟล์ในโฟลเดอร์นี้ด้วยมือ
เพราะทุกครั้งที่รันสคริปต์ จะลบโฟลเดอร์นี้ทิ้งแล้วสร้างใหม่ทั้งหมด

## โครงสร้าง (แยกตามชนิดข้อมูล)

- `products/` สินค้า {len(products)} รายการ แยกไฟล์ตามชนิดผ้า
{product_files}
  - `products.csv` ตารางสินค้าทั้งหมด เปิดด้วย Excel ได้
  - `products.json` ข้อมูลเดียวกันสำหรับสคริปต์
- `categories/` หมวดหมู่
  - `fabric-types.md` ชนิดผ้า ({len(fabric)} หมวด)
  - `applications.md` การใช้งาน ผ้าสำหรับทำอะไร ({len(apps)} หมวด)
  - `brands.md` กลุ่มแบรนด์ในเครือ ({len(brands)} แบรนด์)
- `articles/` บทความความรู้เรื่องผ้า รวม FAQ ({len(blogs)} บทความ)
- `company/contact.md` ช่องทางติดต่อ ขอตัวอย่าง สอบถามราคา

## ใช้กับ Dify

อัปโหลดไฟล์ `.md` ทั้งหมดเข้า Knowledge (ไม่ต้องอัปโหลด CSV/JSON)
ข้อมูลสินค้าแต่ละรายการมี รหัสสินค้า ชื่อ หมวดสินค้า (ชื่อหมวดบนเว็บที่สินค้านั้นอยู่ ช่วยให้ค้นเจอเมื่อลูกค้าพิมพ์ชื่อหมวด) การใช้งาน สเปก น้ำหนักผ้า (GSM) ลิงก์สินค้า และรูปสินค้า (.jpg)
ซึ่ง LLM ใช้สร้างบล็อก cards ให้ปลั๊กอินแสดงเป็นการ์ดสินค้าใน LINE
เว็บไซต์ไม่แสดงราคา บอทจึงไม่ตอบราคา ให้ลูกค้าติดต่อตามช่องทางใน `company/contact.md`
""", encoding="utf-8")
    return {"products": len(products), "product_files": len(groups), "fabric_types": len(fabric),
            "applications": len(apps), "brands": len(brands), "articles": len(blogs)}


# ── main ─────────────────────────────────────────

def tag_products(products: List[Product], fabric: List[dict], apps: List[dict]) -> None:
    """Add the category names that list each product, so a chat that uses a category name finds it."""
    def titles(rows, slug_):
        # general categories first (short URL), then the more specific ones
        return [c["title"] for c in sorted(rows, key=lambda c: c["url"].count("/"))
                if slug_ in c["products"] and c["title"] not in NOT_A_CATEGORY]

    for p in products:
        s = product_slug(p.url)
        p.categories = list(dict.fromkeys(titles(fabric, s)))
        p.applications = list(dict.fromkeys(p.applications + titles(apps, s)))


def crawl(limit: Optional[int], delay: float, offline: bool) -> Dict[str, int]:
    f = Fetcher(delay, offline)
    urls = {name: sitemap_urls(f, name) for name in SITEMAPS}
    if limit:
        urls = {k: v[:limit] for k, v in urls.items()}
    total = sum(len(v) for v in urls.values())
    done = 0

    def pages(name):
        nonlocal done
        for u in urls[name]:
            done += 1
            if done % 25 == 0:
                print(f"  {done}/{total} pages", flush=True)
            page = f.get(u)          # Thai pages only: a page with no Thai version is skipped
            if page:
                yield page, u

    products, contact = [], {}
    for page, u in pages("products"):
        p = parse_product(page, u)
        if p and p.code:
            products.append(p)
            contact = contact or parse_contact(page)
    cats = [c for page, u in pages("category") if (c := parse_category(page, u))]
    enduse = [c for page, u in pages("enduse") if (c := parse_category(page, u))]
    for c in cats + enduse:            # long categories show 40 products per page: read every page
        n = 2
        while c["items"] and len(c["products"]) < c["items"] and n <= 50:
            more = f.get(f"{c['url']}?page={n}")
            new = [s for s in product_slugs(more or "") if s not in c["products"]]
            if not new:
                break
            c["products"] += new
            n += 1
    fabric = [c for c in cats if "/fabric/app/" not in c["url"]]
    apps = [c for c in cats if "/fabric/app/" in c["url"]] + enduse
    tag_products(products, fabric, apps)
    brands = [c for page, u in pages("shops") if (c := parse_category(page, u))]
    blogs = [b for page, u in pages("blogs") if (b := parse_blog(page, u)) and b["body"]]
    if not products:   # site down or layout changed: keep the old files instead of an empty set
        raise RuntimeError("no products found; the old files were not touched")
    return write_all(products, fabric, apps, brands, blogs, contact)


def main(argv=None) -> int:
    global SITE
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="Crawl jongstit.com into docs/knowledge/jongstit/")
    ap.add_argument("--limit", type=int, help="only the first N pages of each sitemap")
    ap.add_argument("--delay", type=float, default=0.7, help="seconds between requests")
    ap.add_argument("--offline", action="store_true", help="use cached pages only")
    ap.add_argument("--site", default=SITE, help="site to crawl (default %(default)s)")
    ap.add_argument("--fresh", action="store_true", help="also delete the page cache and download everything again")
    args = ap.parse_args(argv)
    SITE = args.site.rstrip("/")
    if args.fresh and not args.offline and CACHE.exists():
        shutil.rmtree(CACHE)
    try:
        counts = crawl(args.limit, args.delay, args.offline)
    except RuntimeError as e:
        print(f"FAIL: {e}")
        return 1
    print("OK: " + ", ".join(f"{k}={v}" for k, v in counts.items()) + f" -> {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
