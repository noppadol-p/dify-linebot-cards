"""
Every script must use UTF-8 explicitly for text file I/O and subprocess output (the Windows default encoding is not UTF-8, so Thai text gets garbled).
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCES = [p for d in ("scripts", "core", "endpoints") for p in (ROOT / d).rglob("*.py")] + [ROOT / "main.py"]
CALL = re.compile(r"\.(read_text|write_text)\(|\bopen\(|subprocess\.(run|Popen|check_output)\(")


def calls(text):
    """Extract each call together with its parenthesized arguments (across lines)."""
    for m in CALL.finditer(text):
        depth, i = 0, m.end() - 1
        while i < len(text):
            depth += {"(": 1, ")": -1}.get(text[i], 0)
            if depth == 0:
                break
            i += 1
        yield m.group(0), text[m.start():i + 1]


def test_text_io_always_says_utf8():
    bad = []
    for f in SOURCES:
        if not f.exists():
            continue
        for name, call in calls(f.read_text(encoding="utf-8")):
            binary = re.search(r"""['"][rwa]?b['"]""", call)
            text_mode = name.startswith(".") or "text=True" in call or ("open(" in name and not binary)
            if "subprocess" in name and "text=True" not in call:
                continue          # bytes, or output not read
            if "urlopen(" in call or "webbrowser" in call:
                continue
            if text_mode and "encoding=" not in call:
                bad.append(f"{f.relative_to(ROOT)}: {call[:80]}")
    assert not bad, "missing encoding='utf-8':\n" + "\n".join(bad)


def test_tasks_run_with_utf8():
    text = (ROOT / "scripts" / "auto_setup.py").read_text(encoding="utf-8")
    assert '"PYTHONUTF8": "1"' in text and '"PYTHONIOENCODING": "utf-8"' in text
