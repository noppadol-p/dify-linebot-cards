"""The teaching deck export (scripts/build_deck_pdf.py) builds one page per slide in deck.json order."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build_deck_pdf  # noqa: E402


def test_every_slide_in_order_and_files_exist():
    ids = build_deck_pdf.slide_ids()
    assert len(ids) == len(set(ids))
    html = build_deck_pdf.to_html()
    found = re.findall(r'<section id="([^"]+)"', html)
    assert found == ids


def test_blobs_resolved_to_assets():
    html = build_deck_pdf.to_html()
    assert "/_blob/" not in html
    for name in re.findall(r'src="\.\./assets/([^"]+)"', html):
        assert (ROOT / "docs" / "slides" / "assets" / name).is_file()


def test_print_css_hides_notes_and_keeps_page_size():
    css = build_deck_pdf.PRINT_CSS
    assert "aside { display: none" in css
    assert "1920px 1080px" in css


def test_deck_mentions_current_flow():
    """The deck must follow the current setup: START.MD, stop points, every AI tool, class mode."""
    text = "".join((ROOT / "docs/slides/project/slides" / f"{s}.html").read_text(encoding="utf-8")
                   for s in build_deck_pdf.slide_ids())
    for needed in ("START.MD", "ทำต่อ", "Codex", "VS Code", "CLASS_MODE"):
        assert needed in text, needed
    assert "REMOTE_INSTALL_KEY" not in text   # the old manual remote-debug flow is gone
