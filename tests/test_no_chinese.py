"""
No Chinese text in the repo: code comments are in English, user-facing docs and prompts in Thai.
(Japanese plugin labels in group/linebot.yaml use kana/kanji and are allowed there.)
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# CJK ideographs and full-width punctuation
RANGES = [(0x3400, 0x4DBF), (0x4E00, 0x9FFF), (0xF900, 0xFAFF), (0x3000, 0x303F), (0xFF00, 0xFFEF)]
CHINESE = re.compile("[" + "".join(f"{chr(a)}-{chr(b)}" for a, b in RANGES) + "]")
TEXT = {".py", ".md", ".MD", ".txt", ".yaml", ".yml", ".html", ".css", ".js", ".json", ".toml", ".cfg", ".ini"}
SKIP_DIRS = {".venv", ".git", "__pycache__", "dist", "screenshot", "node_modules", "knowledge"}
JAPANESE_OK = ("group/linebot.yaml",)


def text_files():
    for p in ROOT.rglob("*"):
        rel = p.relative_to(ROOT)
        if p.is_file() and not SKIP_DIRS.intersection(rel.parts) and (p.suffix in TEXT or p.name.startswith(".")):
            yield p, rel.as_posix()


def test_no_chinese_text_in_the_repo():
    found = []
    for p, rel in text_files():
        try:
            lines = p.read_text(encoding="utf-8").splitlines()
        except (UnicodeDecodeError, OSError):
            continue
        for n, line in enumerate(lines, 1):
            if rel in JAPANESE_OK and line.lstrip().startswith("ja_JP:"):
                continue
            if CHINESE.search(line):
                found.append(f"{rel}:{n}: {line.strip()[:80]}")
    assert not found, "Chinese text found (use English or Thai):\n" + "\n".join(found[:30])


def test_plugin_labels_have_no_chinese_locales():
    text = (ROOT / "group" / "linebot.yaml").read_text(encoding="utf-8")
    assert "zh_Hans:" not in text and "zh_Hant:" not in text and "en_US:" in text
