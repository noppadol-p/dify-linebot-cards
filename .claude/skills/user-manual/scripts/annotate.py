"""
Draw notes on a manual picture: boxes around what to look at, arrows, numbered steps and short Thai notes.

    python annotate.py docs/manual/images/x.png \
        --box 425,770,560,800 \
        --step 410,760,1 \
        --arrow 700,500,560,785 \
        --note "700,470,กดปุ่มนี้" \
        --preview <scratch>/x-check.png

Coordinates are pixels of the picture (find them with blur_regions.py grid / words). Shapes are drawn in the
order given, all in one colour (orange by default) so the reader sees at once what was added. The picture is
changed in place: annotate a clean copy (after any blur), and to redo it restore first
(git checkout -- <image>), otherwise the old marks stay.
"""
import argparse
import math
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FONTS = [  # Thai-capable fonts, first found wins
    "C:/Windows/Fonts/LeelawUI.ttf", "C:/Windows/Fonts/tahoma.ttf",
    "/System/Library/Fonts/Supplemental/Thonburi.ttc", "/Library/Fonts/Thonburi.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansThai-Regular.ttf", "/usr/share/fonts/noto/NotoSansThai-Regular.ttf",
]


def font(size: int):
    for f in FONTS:
        if Path(f).exists():
            return ImageFont.truetype(f, size)
    print("WARN: no Thai font found; Thai text may not render", file=sys.stderr)
    return ImageFont.load_default()


def render_texts(texts, size: int, rgb):
    """Thai text as transparent PNG images, drawn by headless Google Chrome (fresh temporary context, never a
    user profile). Pillow without libraqm drops Thai tone marks above vowels (ปุ่ม -> ปุม, ที่ -> ที), so Chrome
    does the text shaping. Returns None when Chrome / Playwright is not available."""
    if not texts:
        return []
    try:
        import html
        import io
        from playwright.sync_api import sync_playwright
    except Exception:
        return None
    colour_css = "#%02x%02x%02x" % rgb
    images = []
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="chrome", headless=True)
            try:
                page = browser.new_page(device_scale_factor=1)
                for t in texts:
                    page.set_content(
                        "<html><body style='margin:0;background:transparent'>"
                        f"<span id='t' style=\"font-family:'Leelawadee UI','Noto Sans Thai',Tahoma,sans-serif;"
                        f"font-size:{size}px;line-height:1.35;color:{colour_css};white-space:pre;"
                        f"display:inline-block\">{html.escape(t)}</span></body></html>")
                    png = page.locator("#t").screenshot(omit_background=True)
                    images.append(Image.open(io.BytesIO(png)).convert("RGBA"))
            finally:
                browser.close()
    except Exception as e:
        print(f"WARN: Chrome text rendering failed ({e}); falling back to Pillow", file=sys.stderr)
        return None
    return images


def ints(text: str, n: int):
    parts = [int(round(float(v))) for v in text.split(",")[:n]]
    if len(parts) != n:
        raise argparse.ArgumentTypeError(f"expected {n} numbers: {text}")
    return parts


def colour(text: str):
    text = text.lstrip("#")
    return tuple(int(text[i:i + 2], 16) for i in (0, 2, 4))


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("image", type=Path)
    ap.add_argument("--box", action="append", default=[], help="x0,y0,x1,y1: rounded frame")
    ap.add_argument("--arrow", action="append", default=[], help="x0,y0,x1,y1: arrow from x0,y0 pointing to x1,y1")
    ap.add_argument("--step", action="append", default=[], help="x,y,N: numbered circle centred at x,y")
    ap.add_argument("--note", action="append", default=[], help='"x,y,text": note with its top-left corner at x,y')
    ap.add_argument("--callout", action="append", default=[], help='"x,y,text,tx,ty": note + arrow to the target tx,ty')
    ap.add_argument("--color", default="f57c00", help="hex colour (default f57c00, orange)")
    ap.add_argument("--scale", type=float, default=0, help="size factor (default: from the picture width)")
    ap.add_argument("--out", type=Path, help="write here instead of in place")
    ap.add_argument("--preview", type=Path, help="also save a copy here to look at")
    args = ap.parse_args(argv)

    im = Image.open(args.image).convert("RGB")
    k = args.scale or max(1.0, im.width / 1280)
    c = colour(args.color)
    d = ImageDraw.Draw(im)
    w = max(2, round(3 * k))

    note_texts = [n.split(",", 2)[2] for n in args.note] + [co.split(",", 2)[2].rsplit(",", 2)[0] for co in args.callout]
    rendered = render_texts(note_texts, round(18 * k), c)
    if rendered is None and any(ord(ch) > 0x0E00 and ord(ch) < 0x0E80 for t in note_texts for ch in t):
        print("WARN: Thai drawn by Pillow: tone marks above vowels may be missing; check the preview",
              file=sys.stderr)
    rendered = iter(rendered or [])

    def note(x, y, text):
        pad = round(7 * k)
        img = next(rendered, None)
        if img is not None:
            l, t, r, b = x, y, x + img.width, y + img.height
        else:
            f = font(round(18 * k))
            l, t, r, b = d.textbbox((x, y), text, font=f)
        box = (l - pad, t - pad, r + pad, b + pad)
        d.rounded_rectangle(box, radius=round(6 * k), fill=(255, 255, 255), outline=c, width=max(2, w - 1))
        if img is not None:
            im.paste(img, (x, y), img)
        else:
            d.text((x, y), text, font=f, fill=c)
        return box

    def arrow(x0, y0, x1, y1):
        d.line([x0, y0, x1, y1], fill=c, width=w)
        ang, head = math.atan2(y1 - y0, x1 - x0), 14 * k
        pts = [(x1, y1)] + [(x1 - head * math.cos(ang + s_), y1 - head * math.sin(ang + s_)) for s_ in (0.45, -0.45)]
        d.polygon(pts, fill=c)

    for b in args.box:
        x0, y0, x1, y1 = ints(b, 4)
        d.rounded_rectangle([x0, y0, x1, y1], radius=round(6 * k), outline=c, width=w)
    for a in args.arrow:
        arrow(*ints(a, 4))
    for s in args.step:
        x, y, n = ints(s, 3)
        r = round(13 * k)
        d.ellipse([x - r, y - r, x + r, y + r], fill=c, outline=(255, 255, 255), width=max(1, w // 2))
        f = font(round(16 * k))
        d.text((x, y), str(n), font=f, fill=(255, 255, 255), anchor="mm")
    for nt in args.note:
        xs, ys, text = nt.split(",", 2)
        note(int(float(xs)), int(float(ys)), text)
    for co in args.callout:
        xs, ys, rest = co.split(",", 2)
        text, tx, ty = rest.rsplit(",", 2)
        tx, ty = int(float(tx)), int(float(ty))
        l, t, r, b = note(int(float(xs)), int(float(ys)), text)
        cx, cy = (l + r) / 2, (t + b) / 2
        # start in the middle of the box side that faces the target
        if abs(tx - cx) * (b - t) > abs(ty - cy) * (r - l):
            sx, sy = (r if tx > cx else l), cy
        else:
            sx, sy = cx, (b if ty > cy else t)
        arrow(sx, sy, tx, ty)

    out = args.out or args.image
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out)
    print(f"OK: annotated {out} (callouts {len(args.callout)}, boxes {len(args.box)}, arrows {len(args.arrow)}, "
          f"steps {len(args.step)}, notes {len(args.note)})")
    if args.preview:
        args.preview.parent.mkdir(parents=True, exist_ok=True)
        im.save(args.preview)
        print(f"OK: preview -> {args.preview}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
