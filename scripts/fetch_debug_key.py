"""
Fetch the plugin remote-debug Host / Port / Key from Dify and write them into .setup.env.

Opens a browser window on Dify. The user signs in there (once; the browser profile
remembers it). The script then calls the same console API the Plugins > Debug panel
uses, GET <console api>/workspaces/current/plugin/debugging-key, with that browser's
cookies, and writes REMOTE_INSTALL_HOST / PORT / KEY into .setup.env
(values the scripts make; .env holds only the user's settings). main.py loads them.

The key goes straight from Dify into .setup.env: it is never printed, so an AI assistant
running this script does not see it.

    python scripts/fetch_debug_key.py                       # Dify Cloud
    python scripts/fetch_debug_key.py --dify-url https://dify.example.com

Needs: pip install playwright   and Google Chrome installed (the script uses Chrome
       with its own profile folder, never your normal Chrome profile)
"""
import argparse
import re
import sys
import time
from pathlib import Path
from typing import Dict, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
from browser_util import DEFAULT_PROFILE, close_chrome, launch_chrome, live_page, own_pages, save_cookies  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DEBUG_KEY_PATH = "/workspaces/current/plugin/debugging-key"
CSRF_COOKIES = ("__Host-csrf_token", "csrf_token")
_PREFIX_RE = re.compile(r"^(https?://[^/]+(?:/[^?#]*?)?/console/api)(?:/|$)")


def console_prefix(url: str) -> Optional[str]:
    """'https://x.ai/console/api/account/profile' -> 'https://x.ai/console/api'."""
    m = _PREFIX_RE.match(url or "")
    return m.group(1) if m else None


def parse_debug_info(data) -> Dict[str, str]:
    """Validate the debugging-key response and return the .env values."""
    if not isinstance(data, dict):
        raise ValueError("unexpected response from Dify")
    key, host, port = data.get("key"), data.get("host"), data.get("port")
    if not key or not host or not str(port).isdigit():
        raise ValueError("Dify did not return key, host and port")
    return {"INSTALL_METHOD": "remote", "REMOTE_INSTALL_HOST": str(host),
            "REMOTE_INSTALL_PORT": str(port), "REMOTE_INSTALL_KEY": str(key)}


def update_env(path: Path, values: Dict[str, str], example: Optional[Path] = None) -> None:
    """Set KEY=VALUE lines in .env, keeping every other line; creates .env from .env.example."""
    if path.exists():
        lines = path.read_text(encoding="utf-8").splitlines()
    elif example and example.exists():
        lines = example.read_text(encoding="utf-8").splitlines()
    else:
        lines = []
    todo = dict(values)
    out = []
    for line in lines:
        name = line.split("=", 1)[0].strip() if "=" in line and not line.lstrip().startswith("#") else None
        if name in todo:
            out.append(f"{name}={todo.pop(name)}")
        else:
            out.append(line)
    out.extend(f"{k}={v}" for k, v in todo.items())
    path.write_text("\n".join(out) + "\n", encoding="utf-8")


def fetch(dify_url: str, profile: Path, timeout: int) -> Dict[str, str]:
    from playwright.sync_api import sync_playwright

    prefixes = []

    def remember(request):
        p = console_prefix(request.url)
        if p and p not in prefixes:
            prefixes.append(p)

    with sync_playwright() as pw:
        ctx = launch_chrome(pw, profile)
        try:
            ctx.on("request", remember)           # every tab, also ones opened during sign-in
            live_page(ctx).goto(dify_url.rstrip("/") + "/plugins", wait_until="domcontentloaded")
            print("A Chrome window is open. Sign in to Dify there if asked; waiting...", flush=True)
            deadline = time.time() + timeout
            while time.time() < deadline:
                for prefix in list(prefixes):
                    csrf = next((c["value"] for c in ctx.cookies() if c["name"] in CSRF_COOKIES), "")
                    resp = ctx.request.get(prefix + DEBUG_KEY_PATH, headers={"X-CSRF-Token": csrf})
                    if resp.ok:
                        return parse_debug_info(resp.json())
                    if resp.status == 403:
                        raise PermissionError("this Dify account is not allowed to debug plugins "
                                              "(ask a workspace admin, or change Plugin debug permission)")
                if not own_pages(ctx):
                    # the user closed the tab: open Dify again instead of failing
                    live_page(ctx).goto(dify_url.rstrip("/") + "/plugins", wait_until="domcontentloaded")
                save_cookies(ctx, profile)
                time.sleep(2)
            raise TimeoutError("timed out waiting for Dify sign-in")
        finally:
            close_chrome(ctx, profile)


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="Fetch Dify plugin debug Host/Port/Key into .setup.env")
    ap.add_argument("--dify-url", default="https://cloud.dify.ai")
    ap.add_argument("--profile", type=Path, default=DEFAULT_PROFILE, help="browser profile folder (keeps the login)")
    ap.add_argument("--timeout", type=int, default=300, help="seconds to wait for sign-in")
    args = ap.parse_args(argv)
    try:
        import playwright  # noqa: F401
    except ImportError:
        print("FAIL: playwright is not installed. Run: <venv python> -m pip install -r requirements-setup.txt")
        return 2
    try:
        values = fetch(args.dify_url, args.profile, args.timeout)
    except Exception as e:
        print(f"FAIL: {e}")
        return 1
    update_env(ROOT / ".setup.env", values)
    print(f"OK: saved REMOTE_INSTALL_HOST/PORT/KEY to .setup.env "
          f"({values['REMOTE_INSTALL_HOST']}:{values['REMOTE_INSTALL_PORT']}, key hidden)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
