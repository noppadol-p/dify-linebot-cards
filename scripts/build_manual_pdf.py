"""
Build the Thai user manual PDF from docs/manual/README.md.

    python scripts/build_manual_pdf.py            # -> docs/manual/manual-th.pdf
    python scripts/build_manual_pdf.py --html     # also keep the intermediate HTML (docs/manual/manual-th.html)
    python scripts/build_manual_pdf.py --out <folder>/check.pdf   # build elsewhere, e.g. to compare during a review

Markdown is turned into HTML with markdown-it-py (installed with the plugin requirements), then the
installed Google Chrome prints it to PDF in headless mode with a temporary profile (never the project
Chrome profile or the user's own Chrome). Pictures come from docs/manual/images/.
"""
import argparse
import html
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANUAL = ROOT / "docs" / "manual"
SOURCE = MANUAL / "README.md"
PDF = MANUAL / "manual-th.pdf"

CSS = """
@page { size: A4; margin: 16mm 14mm 18mm 14mm; }
body { font-family: 'Noto Sans Thai', 'Leelawadee UI', 'Tahoma', sans-serif; font-size: 10.5pt;
       line-height: 1.6; color: #1f2933; }
h1 { font-size: 21pt; color: #06873a; margin: 0 0 6pt; }
h2 { font-size: 15pt; color: #06873a; border-bottom: 2px solid #06c755; padding-bottom: 3pt;
     margin-top: 18pt; page-break-after: avoid; }
h2 + * { page-break-before: avoid; }
h3 { font-size: 12.5pt; margin-top: 14pt; page-break-after: avoid; }
p, li { orphans: 3; widows: 3; }
img { display: block; max-width: 100%; max-height: 92mm; margin: 6pt auto 2pt; border: 1px solid #d5dbe1;
      border-radius: 4px; page-break-inside: avoid; }
p:has(> img) { page-break-inside: avoid; }
p:has(+ p > img), blockquote:has(+ p > img) { break-after: avoid; }  /* keep the lead-in text with its picture */
em { color: #52606d; }
table { border-collapse: collapse; width: 100%; margin: 6pt 0; font-size: 9.5pt; page-break-inside: auto; }
th, td { border: 1px solid #cbd2d9; padding: 3pt 5pt; vertical-align: top; text-align: left; }
th { background: #e8f8ee; }
tr { page-break-inside: avoid; }
code { font-family: Consolas, 'Courier New', monospace; font-size: 9pt; background: #f1f3f5;
       padding: 0 2pt; border-radius: 2px; }
pre { background: #f6f8fa; border: 1px solid #d5dbe1; border-radius: 4px; padding: 6pt 8pt;
      white-space: pre-wrap; page-break-inside: avoid; }
pre code { background: none; padding: 0; }
pre.diff { background: #fff5f5; border-color: #f5a3a3; color: #c62828; }
blockquote { margin: 6pt 0; padding: 4pt 10pt; border-left: 4px solid #06c755; background: #f3fbf6; }
hr { border: 0; border-top: 1px solid #d5dbe1; margin: 12pt 0; }
a { color: #0b6bcb; text-decoration: none; }
"""


def slug(text: str) -> str:
    """GitHub-style heading id, so the table of contents links work in the PDF too."""
    text = re.sub(r"<[^>]+>", "", text).strip().lower()
    text = re.sub(r"[^\w฀-๿\- ]", "", text)
    return text.replace(" ", "-")


def to_html(markdown: str) -> str:
    from markdown_it import MarkdownIt
    md = MarkdownIt("commonmark", {"html": False}).enable("table")
    body = md.render(markdown)
    body = re.sub(r"<(h[1-3])>(.*?)</\1>", lambda m: f'<{m.group(1)} id="{slug(m.group(2))}">{m.group(2)}</{m.group(1)}>',
                  body)
    body = body.replace('<pre><code class="language-diff">', '<pre class="diff"><code>')
    # A link to a file of the project (../../START.MD) would become file:///<this computer's folder> in the
    # PDF: it opens nowhere else and shows a local path. Keep the text, bold, without the link.
    body = re.sub(r'<a href="(?!https?:|mailto:|#)[^"]*">(.*?)</a>', r"<strong>\1</strong>", body)
    title = html.escape(markdown.splitlines()[0].lstrip("# ").strip())
    return (f'<!DOCTYPE html><html lang="th"><head><meta charset="utf-8"><title>{title}</title>'
            f"<style>{CSS}</style></head><body>{body}</body></html>")


def print_pdf(html_file: Path, pdf: Path) -> None:
    sys.path.insert(0, str(ROOT / "scripts"))
    from browser_util import chrome_exe
    exe = chrome_exe()
    if not exe:
        raise RuntimeError("Google Chrome not found (README.md > Requirements)")
    profile = Path(tempfile.mkdtemp(prefix="manual-pdf-"))
    try:
        subprocess.run([exe, "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={profile}",
                        "--no-pdf-header-footer", "--virtual-time-budget=10000",
                        f"--print-to-pdf={pdf}", html_file.as_uri()],
                       check=True, timeout=180, capture_output=True)
    finally:
        shutil.rmtree(profile, ignore_errors=True)


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="Build docs/manual/manual-th.pdf from docs/manual/README.md")
    ap.add_argument("--html", action="store_true", help="keep the intermediate HTML file")
    ap.add_argument("--out", type=Path, default=PDF, help="PDF to write (default docs/manual/manual-th.pdf)")
    args = ap.parse_args(argv)
    out = args.out.resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    html_file = MANUAL / "manual-th.html"       # next to README.md so images/ paths work
    html_file.write_text(to_html(SOURCE.read_text(encoding="utf-8")), encoding="utf-8")
    try:
        print_pdf(html_file, out)
    finally:
        if not args.html:
            html_file.unlink(missing_ok=True)
    shown = out.relative_to(ROOT) if out.is_relative_to(ROOT) else out
    print(f"OK: {shown} ({out.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
