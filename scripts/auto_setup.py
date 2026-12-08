"""
Run the whole setup in one go; the user only watches (and signs in once per platform
if Chrome has never been signed in there).

    python scripts/auto_setup.py                  # reset and build everything (default)
    python scripts/auto_setup.py --resume         # continue from the existing system
    python scripts/auto_setup.py --dify-url https://dify.example.com

Steps (each one checks the login first; when a platform is already signed in, it goes
straight on to the next step):
  1. crawl_jongstit.py   product data from dev.jongstit.com -> docs/knowledge/jongstit/
  2. openrouter_key.py   OpenRouter key (existing key, or sign up/in with the first Gmail)
  3. dify_setup.py       Dify: models, knowledge, Chatflow, plugin, endpoint, LINE webhook

Stops at the first step that fails and says which one. Never prints secrets.
"""
import argparse
import subprocess
import sys
import time
from pathlib import Path
from typing import List, Tuple

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def steps(args) -> List[Tuple[str, List[str]]]:
    crawl = ["crawl_jongstit.py"] + (["--offline"] if args.resume else [])
    dify = ["dify_setup.py", "--dify-url", args.dify_url] + (["--resume"] if args.resume else [])
    return [("ดึงข้อมูลสินค้าจากเว็บ", crawl),
            ("OpenRouter API Key", ["openrouter_key.py"]),
            ("ตั้งค่า Dify", dify)]


def run(argv=None, runner=subprocess.call) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="Run the full setup (crawl, OpenRouter, Dify)")
    ap.add_argument("--dify-url", default="https://cloud.dify.ai")
    ap.add_argument("--resume", action="store_true", help="continue from the existing system (no reset)")
    args = ap.parse_args(argv)
    plan = steps(args)
    print(f"Auto setup: {'resume' if args.resume else 'reset and build again'}; {len(plan)} steps", flush=True)
    for i, (title, cmd) in enumerate(plan, 1):
        print(f"\n=== {i}/{len(plan)} {title} ===", flush=True)
        t0 = time.time()
        code = runner([sys.executable, str(HERE / cmd[0]), *cmd[1:]], cwd=str(ROOT))
        if code != 0:
            print(f"\nSTOPPED at step {i}/{len(plan)} ({title}), exit code {code}. Fix it, then run again "
                  f"(add --resume to keep what is already done).")
            return code
        print(f"--- step {i} done in {time.time() - t0:.0f}s ---", flush=True)
    print("\nALL STEPS DONE")
    return 0


if __name__ == "__main__":
    sys.exit(run())
