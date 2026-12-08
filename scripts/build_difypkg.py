"""
Build the plugin package (dist/linebot_cards-<version>.difypkg) for a permanent
install in Dify. A .difypkg is a zip of the plugin files; files matched by
.difyignore (docs, scripts, tests, .env, .venv, ...) are left out.

    python scripts/build_difypkg.py            # -> dist/linebot_cards-0.1.5.difypkg

Standard library only.
"""
import fnmatch
import re
import sys
import zipfile
from pathlib import Path
from typing import List, Tuple

ROOT = Path(__file__).resolve().parent.parent
MUST_HAVE = ("manifest.yaml", "main.py", "requirements.txt")


def read_patterns(path: Path) -> List[Tuple[str, bool, bool]]:
    """(pattern, directory_only, anchored) for each non-comment line of a gitignore-style file."""
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or line.startswith("!"):
            continue
        dir_only = line.endswith("/")
        line = line.rstrip("/")
        anchored = line.startswith("/") or "/" in line
        out.append((line.lstrip("/"), dir_only, anchored))
    return out


def ignored(rel: str, is_dir: bool, patterns) -> bool:
    parts = rel.split("/")
    for pat, dir_only, anchored in patterns:
        if anchored:
            if fnmatch.fnmatch(rel, pat) and (is_dir or not dir_only):
                return True
            continue
        # a name pattern matches the file itself or any parent folder
        names = parts if not dir_only else (parts if is_dir else parts[:-1])
        if any(fnmatch.fnmatch(n, pat) for n in names):
            return True
    return False


def package_files(root: Path = ROOT) -> List[Path]:
    patterns = read_patterns(root / ".difyignore") if (root / ".difyignore").exists() else []
    files = []
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root).as_posix()
        if path.is_file() and not ignored(rel, False, patterns):
            files.append(path)
    return files


def version(root: Path = ROOT) -> str:
    m = re.search(r"^version:\s*([\w.\-]+)", (root / "manifest.yaml").read_text(encoding="utf-8"), re.M)
    return m.group(1) if m else "0.0.0"


def build(root: Path = ROOT, out_dir: Path = None) -> Path:
    files = package_files(root)
    names = {f.relative_to(root).as_posix() for f in files}
    missing = [m for m in MUST_HAVE if m not in names]
    if missing:
        raise RuntimeError("missing in package: " + ", ".join(missing))
    out_dir = out_dir or root / "dist"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"linebot_cards-{version(root)}.difypkg"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in files:
            z.write(f, f.relative_to(root).as_posix())
    return out


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    out = build()
    with zipfile.ZipFile(out) as z:
        n = len(z.namelist())
    print(f"OK: {out.relative_to(ROOT)} ({n} files, {out.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
