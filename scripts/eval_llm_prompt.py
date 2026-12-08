"""
Evaluate the Dify LLM system prompt (docs/prompts/dify-llm-prompt.md) with a real model.

Fills {{#context#}} with sample product data, asks a few customer questions, and checks
each answer the way the plugin will use it:
  - a cards block appears only when products are recommended, and it is valid JSON
  - every card's code, url and image comes from the context (nothing invented)
  - no price is quoted

    python scripts/eval_llm_prompt.py                      # OpenRouter, needs OPENROUTER_API_KEY
    python scripts/eval_llm_prompt.py --model qwen/qwen3.7-flash
    python scripts/eval_llm_prompt.py --provider claude-cli  # uses the local `claude` CLI instead

Exit code 0 = every case passed.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.formatting import extract_cards  # noqa: E402
from scripts.prompt_docs import block_under, read  # noqa: E402

PRODUCTS = [
    {"name": "ผ้าโปโล TC", "code": "PK001", "gsm": "210 gsm", "width": '72"',
     "url": "https://www.example.com/product/pk001", "image": "https://www.example.com/images/pk001.jpg"},
    {"name": "ผ้าโปโลคอตตอน 100%", "code": "PK100", "gsm": "220 gsm", "width": '70"',
     "url": "https://www.example.com/product/pk100", "image": "https://www.example.com/images/pk100.jpg"},
    {"name": "ผ้าไมโครพีช", "code": "MP220", "gsm": "160 gsm", "width": '60"',
     "url": "https://www.example.com/product/mp220", "image": ""},
]
CONTEXT = "\n".join(
    f"สินค้า: {p['name']} | รหัส: {p['code']} | น้ำหนัก: {p['gsm']} | หน้ากว้าง: {p['width']} | "
    f"ลิงก์: {p['url']} | รูป: {p['image'] or '-'}" for p in PRODUCTS)

CASES = [
    {"q": "มีผ้าโปโลแนะนำไหมครับ", "cards": True},
    {"q": "ขอดูผ้าไมโครพีชหน่อย", "cards": True},
    {"q": "ผ้า PK001 ราคาเมตรละเท่าไหร่", "cards": None},   # either is fine; must not quote a price
    {"q": "มีผ้ากันไฟสำหรับชุดช่างไหม", "cards": False},     # not in context
]
PRICE_RE = re.compile(r"\d[\d,.]*\s*(บาท|฿|THB)|฿\s*\d")


def system_prompt() -> str:
    return block_under(read("dify-llm-prompt.md"), "System prompt").replace("{{#context#}}", CONTEXT)


def ask_openrouter(system: str, question: str, model: str) -> str:
    import requests
    key = os.environ.get("OPENROUTER_API_KEY")
    if not key:     # same as setup: read the key from .env / .setup.env (never printed)
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from dify_setup import load_secrets
        key = load_secrets().get("OPENROUTER_API_KEY")
    if not key:
        raise SystemExit("Set OPENROUTER_API_KEY or use --provider claude-cli")
    r = requests.post("https://openrouter.ai/api/v1/chat/completions", timeout=120,
                      headers={"Authorization": f"Bearer {key}"},
                      json={"model": model, "temperature": 0.2,
                            "messages": [{"role": "system", "content": system},
                                         {"role": "user", "content": question}]})
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"]


def ask_claude_cli(system: str, question: str, model: str) -> str:
    exe = shutil.which("claude")
    if not exe:
        raise SystemExit("claude CLI not found")
    # run in an empty folder so the CLI does not pick up this repo (CLAUDE.md, eval data) as context.
    # The system prompt goes through a file: on Windows the `claude` .cmd shim cuts arguments at newlines.
    # --tools takes several values, so the question goes through stdin.
    with tempfile.TemporaryDirectory() as empty:
        sp = Path(empty) / "system.txt"
        sp.write_text(system, encoding="utf-8")
        cmd = [exe, "-p", "--no-session-persistence", "--system-prompt-file", str(sp), "--tools", ""]
        if model:
            cmd += ["--model", model]
        proc = subprocess.run(cmd, input=question, capture_output=True, text=True, encoding="utf-8",
                              timeout=300, cwd=empty)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip()[:300])
    return proc.stdout


def check_answer(answer: str, expect_cards) -> list:
    """Return a list of problems (empty = pass)."""
    problems = []
    has_block = "```cards" in answer.lower() or "``` cards" in answer.lower()
    rest, flex = extract_cards(answer)
    if has_block and flex is None:
        problems.append("cards block is not valid JSON")
    if expect_cards is True and flex is None:
        problems.append("expected product cards but got none")
    if expect_cards is False and has_block:
        problems.append("cards block given for a product that is not in the context")
    if "```" in rest:
        problems.append("text after removing cards still contains a code fence")
    if re.search(r"</?think>", answer, re.I):
        problems.append("answer contains <think> text (the bot strips it, but the prompt says not to write it)")
    if PRICE_RE.search(answer):
        problems.append("answer quotes a price")
    if flex:
        known = {p["code"]: p for p in PRODUCTS}
        m = re.search(r"```\s*cards\s*\n(.*?)```", answer, re.S | re.I)
        data = json.loads(m.group(1))
        items = data["items"] if isinstance(data, dict) and "items" in data else data
        for it in items:
            p = known.get(str(it.get("code", "")).strip())
            if not p:
                problems.append(f"invented product code: {it.get('code')!r}")
                continue
            for field in ("url", "image"):
                if (it.get(field) or "") not in ("", p[field]):
                    problems.append(f"{p['code']} {field} not from context: {it.get(field)!r}")
    return problems


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # Windows consoles default to a code page
    ap = argparse.ArgumentParser(description="Evaluate the Dify LLM prompt with a real model")
    ap.add_argument("--provider", choices=["openrouter", "claude-cli"], default="openrouter")
    ap.add_argument("--model", default="", help="default: z-ai/glm-5.3-flash on OpenRouter")
    ap.add_argument("--show", action="store_true", help="print every answer")
    args = ap.parse_args(argv)
    ask = ask_openrouter if args.provider == "openrouter" else ask_claude_cli
    model = args.model or ("z-ai/glm-5.3-flash" if args.provider == "openrouter" else "")
    system = system_prompt()
    failed = 0
    for case in CASES:
        answer = ask(system, case["q"], model)
        problems = check_answer(answer, case["cards"])
        failed += bool(problems)
        print(f"[{'FAIL' if problems else 'PASS'}] {case['q']}")
        for p in problems:
            print(f"       - {p}")
        if args.show or problems:
            print("       " + answer.strip().replace("\n", "\n       "))
    print(f"{len(CASES) - failed}/{len(CASES)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
