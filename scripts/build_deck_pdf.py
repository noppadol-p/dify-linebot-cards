"""
Build the teaching deck PDF docs/doc.pdf from docs/slides/project/.

    python scripts/build_deck_pdf.py              # -> docs/doc.pdf
    python scripts/build_deck_pdf.py --html       # also keep the intermediate HTML (docs/slides/project/deck-print.html)
    python scripts/build_deck_pdf.py --out <folder>/check.pdf

The slides are docs/slides/project/slides/<id>.html in the order of deck.json, styled by deck.css and the
fonts listed in deck.json "faces". Each <section> becomes one 1920x1080 px page (1440x810 pt, as before); speaker notes (<aside>) and the
entry animation are left out. Pictures referenced as /_blob/<hash> are taken from docs/slides/assets/ via
blob-map.json. Chrome prints it in headless mode with a temporary profile (build_manual_pdf.print_pdf).
"""
import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SLIDES = ROOT / "docs" / "slides"
PROJECT = SLIDES / "project"
PDF = ROOT / "docs" / "doc.pdf"

PRINT_CSS = """
@page { size: 1920px 1080px; margin: 0; }
html, body { margin: 0; padding: 0; }
body { counter-reset: page; }
section { width: 1920px; height: 1080px; overflow: hidden; position: relative; break-after: page; }
section:last-of-type { break-after: auto; }
aside { display: none !important; }
.rise { animation: none !important; opacity: 1 !important; transform: none !important; }
"""


def slide_ids() -> list[str]:
    deck = json.loads((PROJECT / "deck.json").read_text(encoding="utf-8"))
    return deck["order"]


def to_html() -> str:
    deck = json.loads((PROJECT / "deck.json").read_text(encoding="utf-8"))
    blobs = json.loads((SLIDES / "assets" / "blob-map.json").read_text(encoding="utf-8"))
    links = "".join(f'<link rel="stylesheet" href="{f["href"]}">' for f in deck.get("faces", {}).values())
    css = (PROJECT / "deck.css").read_text(encoding="utf-8")
    body = []
    for sid in deck["order"]:
        body.append((PROJECT / "slides" / f"{sid}.html").read_text(encoding="utf-8"))
    html = "\n".join(body)
    html = re.sub(r'/_blob/([0-9a-f]+)', lambda m: f"../assets/{blobs[m.group(1)]}", html)
    return (f'<!DOCTYPE html><html lang="th"><head><meta charset="utf-8"><title>{deck.get("title", "deck")}</title>'
            f"{links}<style>{css}\n{PRINT_CSS}</style></head><body>{html}</body></html>")


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="Build docs/doc.pdf from docs/slides/project/")
    ap.add_argument("--html", action="store_true", help="keep the intermediate HTML file")
    ap.add_argument("--out", type=Path, default=PDF, help="PDF to write (default docs/doc.pdf)")
    args = ap.parse_args(argv)
    sys.path.insert(0, str(ROOT / "scripts"))
    from build_manual_pdf import print_pdf
    out = args.out.resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    html_file = PROJECT / "deck-print.html"     # inside the project folder so ../assets/ paths work
    html_file.write_text(to_html(), encoding="utf-8")
    try:
        print_pdf(html_file, out)
    finally:
        if not args.html:
            html_file.unlink(missing_ok=True)
    shown = out.relative_to(ROOT) if out.is_relative_to(ROOT) else out
    print(f"OK: {shown} ({len(slide_ids())} slides, {out.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
