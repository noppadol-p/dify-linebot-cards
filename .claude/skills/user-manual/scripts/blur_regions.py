"""
Find and blur regions of a manual picture (personal data, webhook URLs) with Pillow.

    # 1. see coordinates: writes a copy with a labelled pixel grid (optionally cropped and zoomed)
    python blur_regions.py grid  docs/manual/images/x.png  --out <scratch>/x-grid.png  [--crop 880,150,1270,300] [--step 50]

    # 2. exact edges: x extents of each glyph (or word, with --gap 5) on one text line
    python blur_regions.py words docs/manual/images/x.png --box 440,240,760,272

    # 3. blur: pixelate + soften each box in place (x0,y0,x1,y1 in pixels of the original image)
    python blur_regions.py blur  docs/manual/images/x.png  --box 992,194,1085,288 [--box ...]  --preview <scratch>/x-check.png

The preview is a crop around all boxes (with a margin) so the result can be checked at full size.
Blurring is destructive: to move a box, restore the original first (git checkout -- <image>) and blur again,
otherwise the old blur stays in the picture.
"""
import argparse
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter


def parse_box(text: str):
    parts = [int(round(float(v))) for v in text.split(",")]
    if len(parts) != 4 or parts[0] >= parts[2] or parts[1] >= parts[3]:
        raise argparse.ArgumentTypeError(f"box must be x0,y0,x1,y1 with x0<x1 and y0<y1: {text}")
    return tuple(parts)


def grid(src: Path, out: Path, crop=None, step: int = 50) -> None:
    im = Image.open(src).convert("RGB")
    ox, oy = 0, 0
    if crop:
        im = im.crop(crop)
        ox, oy = crop[0], crop[1]
    # zoom so that grid lines are at least ~40 output pixels apart and their labels do not overlap
    zoom = 1 if not crop else max(1, min(6, 40 // max(1, step), 1400 // max(1, im.width)))
    zoom = max(zoom, 2) if crop and max(im.size) < 700 else zoom
    if zoom > 1:
        im = im.resize((im.width * zoom, im.height * zoom), Image.LANCZOS)
    draw = ImageDraw.Draw(im)
    first_x = (-ox) % step
    for x in range(first_x, im.width // zoom + 1, step):
        X = x * zoom
        draw.line([(X, 0), (X, im.height)], fill=(255, 0, 0), width=1)
        draw.text((X + 2, 2), str(x + ox), fill=(255, 0, 0))
    first_y = (-oy) % step
    for y in range(first_y, im.height // zoom + 1, step):
        Y = y * zoom
        draw.line([(0, Y), (im.width, Y)], fill=(0, 0, 255), width=1)
        draw.text((2, Y + 2), str(y + oy), fill=(0, 0, 255))
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out)
    print(f"OK: grid -> {out} (labels are pixels of the original image)")


def words(src: Path, box, gap: int = 1, dark: int = 150) -> None:
    """Print the x extents of the text runs inside box (one text line), and its y extent, in original pixels.
    Text = pixels darker than `dark` (0-255); a run ends at `gap` or more empty columns. gap 1 gives about one
    run per glyph (a wide letter such as 'h' or 'm' may give two; '//' may give one), so on a URL line count the
    runs of 'https://' and the next run is the first letter of the subdomain; '.' runs have width 1-2. gap 5
    gives words. Compare with the picture (grid) before blurring."""
    im = Image.open(src).convert("L").crop(box)
    w, h = im.size
    px = im.load()
    cols = [any(px[x, y] < dark for y in range(h)) for x in range(w)]
    rows = [y for y in range(h) if any(px[x, y] < dark for x in range(w))]
    if not rows:
        print("no text found in box (try a higher --dark for light text)")
        return
    runs, start, empty = [], None, 0
    for x, c in enumerate(cols + [False] * gap):
        if c:
            if start is None:
                start = x
            empty, last = 0, x
        elif start is not None:
            empty += 1
            if empty >= gap:
                runs.append((start, last))
                start = None
    print(f"text rows: y {box[1] + rows[0]}..{box[1] + rows[-1]}; {len(runs)} runs (x0-x1):")
    print("  ".join(f"{i}:{box[0] + a}-{box[0] + b}" for i, (a, b) in enumerate(runs, 1)))


def blur(src: Path, boxes, preview: Path = None) -> None:
    im = Image.open(src).convert("RGB")
    for b in boxes:
        b = (max(0, b[0]), max(0, b[1]), min(im.width, b[2]), min(im.height, b[3]))
        region = im.crop(b)
        small = region.resize((max(1, region.width // 8), max(1, region.height // 8)), Image.BILINEAR)
        region = small.resize(region.size, Image.NEAREST).filter(ImageFilter.GaussianBlur(3))
        im.paste(region, b)
    im.save(src)
    print(f"OK: blurred {len(boxes)} box(es) in {src}")
    if preview:
        m = 60
        x0 = max(0, min(b[0] for b in boxes) - m)
        y0 = max(0, min(b[1] for b in boxes) - m)
        x1 = min(im.width, max(b[2] for b in boxes) + m)
        y1 = min(im.height, max(b[3] for b in boxes) + m)
        preview.parent.mkdir(parents=True, exist_ok=True)
        im.crop((x0, y0, x1, y1)).save(preview)
        print(f"OK: preview -> {preview}")


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("grid", help="write a copy with a coordinate grid")
    g.add_argument("image", type=Path)
    g.add_argument("--out", type=Path, required=True)
    g.add_argument("--crop", type=parse_box)
    g.add_argument("--step", type=int, default=50)
    t = sub.add_parser("words", help="print the x extents of text runs inside a box")
    t.add_argument("image", type=Path)
    t.add_argument("--box", type=parse_box, required=True)
    t.add_argument("--gap", type=int, default=1)
    t.add_argument("--dark", type=int, default=150)
    b = sub.add_parser("blur", help="blur boxes in place")
    b.add_argument("image", type=Path)
    b.add_argument("--box", type=parse_box, action="append", required=True)
    b.add_argument("--preview", type=Path)
    args = ap.parse_args(argv)
    if args.cmd == "grid":
        grid(args.image, args.out, args.crop, args.step)
    elif args.cmd == "words":
        words(args.image, args.box, args.gap, args.dark)
    else:
        blur(args.image, args.box, args.preview)
    return 0


if __name__ == "__main__":
    sys.exit(main())
