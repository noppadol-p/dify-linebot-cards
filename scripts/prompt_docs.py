"""Read fenced code blocks out of the prompt documents in docs/prompts/."""
import re
from pathlib import Path
from typing import Dict, List

ROOT = Path(__file__).resolve().parent.parent
PROMPTS = ROOT / "docs" / "prompts"

# An opening fence of 3+ backticks closes only on a line with the same backticks.
_FENCE_RE = re.compile(r"^(?P<fence>`{3,})(?P<lang>[^\n`]*)\n(?P<body>.*?)\n(?P=fence)[ \t]*$", re.S | re.M)


def fenced_blocks(markdown: str) -> List[Dict[str, str]]:
    """Top-level fenced blocks in order: [{"lang": "text", "body": "..."}]."""
    return [{"lang": m.group("lang").strip(), "body": m.group("body")} for m in _FENCE_RE.finditer(markdown)]


def block_under(markdown: str, heading: str) -> str:
    """Body of the first fenced block after the '## heading' line."""
    idx = markdown.find(f"## {heading}")
    if idx < 0:
        raise KeyError(f"heading not found: {heading}")
    blocks = fenced_blocks(markdown[idx:])
    if not blocks:
        raise KeyError(f"no code block under: {heading}")
    return blocks[0]["body"]


def read(name: str) -> str:
    return (PROMPTS / name).read_text(encoding="utf-8")
