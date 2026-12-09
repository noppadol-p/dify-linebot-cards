"""
Open the project Chrome with the sign-in pages the setup needs, and leave them open.

    python scripts/open_logins.py              # tab 1 LINE OA Manager, tab 2 Dify, tab 3 LINE Developers Console
    python scripts/open_logins.py --no-wait    # open the tabs, report, and leave them open

Tab 1 is LINE Official Account Manager (manager.line.biz), tab 2 is Dify (cloud.dify.ai), tab 3 is the
LINE Developers Console (developers.line.biz/console), which keeps its own sign-in apart from the OA Manager
(the line task reads the channel access token there; seen signed out on its own 2026-12-09).
A tab that is not signed in stays open on its sign-in page for the user; nothing is clicked or
typed (passwords are only typed by the user). Chrome is the project Chrome (its own profile,
CDP 127.0.0.1:9333), so the setup scripts later join the same window and find the logins there.
The tabs and Chrome are never closed by this script.

Exit code: 0 = all signed in, 3 = still waiting for the user when the time ran out / --no-wait.
"""
import argparse
import sys
import time
from pathlib import Path
from urllib.parse import unquote, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))

LINE_URL = "https://manager.line.biz/"
CONSOLE_URL = "https://developers.line.biz/console/"
DIFY_URL = "https://cloud.dify.ai"


def line_signed_in(url: str) -> bool:
    """manager.line.biz sends a visitor who is not signed in to account.line.biz/login."""
    u = urlparse(url or "")
    return u.hostname == "manager.line.biz" and "login" not in u.path


def dify_signed_in(url: str, dify_url: str = DIFY_URL) -> bool:
    """Dify sends a visitor who is not signed in to /signin (also /signup, /oauth...)."""
    u = urlparse(url or "")
    return (u.hostname == urlparse(dify_url).hostname and
            not any(p in u.path for p in ("/signin", "/signup", "/oauth", "/install", "/activate", "/reset-password")))


def console_signed_in(url: str) -> bool:
    """developers.line.biz sends a visitor who is not signed in to the LINE Business ID login (account.line.biz)."""
    u = urlparse(url or "")
    return u.hostname == "developers.line.biz" and "login" not in u.path


LOGIN_HOSTS = {"account.line.biz", "access.line.me"}
LINE_HOSTS = {"manager.line.biz"} | LOGIN_HOSTS


def line_tab_kind(url: str) -> str:
    """'console' / 'oa' / '' for a tab: both LINE sites use the same login pages, told apart by the redirect."""
    u = urlparse(url or "")
    if u.hostname == "developers.line.biz":
        return "console"
    if u.hostname == "manager.line.biz":
        return "oa"
    if u.hostname in LOGIN_HOSTS:
        return "console" if "developers.line.biz" in unquote(url) else "oa"
    return ""


def existing_tab(ctx, hosts, skip=None, kind=None):
    """An open tab on one of these hosts (the sign-in tab of an earlier run); it is only read, not moved.
    `kind` ('oa' / 'console') keeps the two LINE tabs apart."""
    for page in ctx.pages:
        try:
            if page is skip or page.is_closed() or urlparse(page.url).hostname not in hosts:
                continue
            if kind and line_tab_kind(page.url) != kind:
                continue
            return page
        except Exception:
            continue
    return None


def state(tabs) -> dict:
    out = {}
    for name, page, check in tabs:
        try:
            out[name] = "signed in" if check(page.url) else "waiting for sign-in"
        except Exception:
            out[name] = "tab closed"
    return out


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="Open LINE OA Manager (tab 1), Dify (tab 2) and LINE Developers Console (tab 3) sign-in pages and leave them open")
    ap.add_argument("--dify-url", default=DIFY_URL)
    ap.add_argument("--timeout", type=int, default=900, help="seconds to wait for the user to sign in")
    ap.add_argument("--no-wait", action="store_true", help="open the tabs, report, and exit (tabs stay open)")
    args = ap.parse_args(argv)

    from playwright.sync_api import sync_playwright
    from browser_util import _port_open, CDP_PORT, launch_chrome, own_pages, save_cookies
    from dify_console import default_language

    with sync_playwright() as pw:
        ctx = launch_chrome(pw)
        shared = _port_open(CDP_PORT)
        blank = own_pages(ctx)[0]
        default_language(ctx, args.dify_url)          # Dify menus in Thai, also on the sign-in page
        # run again (e.g. after WAITING): use the LINE / Dify tabs that are already open, never a second set
        line = existing_tab(ctx, LINE_HOSTS, blank, kind="oa")
        dify = existing_tab(ctx, {urlparse(args.dify_url).hostname}, blank)
        console = existing_tab(ctx, {"developers.line.biz"} | LOGIN_HOSTS, blank, kind="console")
        if not line:
            line = blank
            line.goto(LINE_URL, wait_until="domcontentloaded")
        if not dify:
            dify = ctx.new_page()
            dify.goto(args.dify_url.rstrip("/") + "/apps", wait_until="domcontentloaded")
        if not console:
            console = ctx.new_page()
            console.goto(CONSOLE_URL, wait_until="domcontentloaded")
        if blank not in (line, dify, console):
            blank.close()                               # our extra empty tab is not needed
        time.sleep(4)                                    # let the sign-in redirects finish
        tabs = [("tab 1 LINE Official Account Manager", line, line_signed_in),
                ("tab 2 Dify", dify, lambda u: dify_signed_in(u, args.dify_url)),
                ("tab 3 LINE Developers Console", console, console_signed_in)]
        last = None
        deadline = time.time() + (0 if args.no_wait else args.timeout)
        while True:
            now = state(tabs)
            if now != last:
                for k, v in now.items():
                    print(f"{k}: {v}", flush=True)
                last = now
            if all(v == "signed in" for v in now.values()):
                save_cookies(ctx)
                print("DONE: LINE (OA Manager, Developers Console) and Dify are signed in; the tabs stay open", flush=True)
                code = 0
                break
            if any(v == "tab closed" for v in now.values()):
                print("NOTE: a sign-in tab was closed; run this script again to open it", flush=True)
            if time.time() >= deadline:
                save_cookies(ctx)
                waiting = [k.split(" ", 2)[2] for k, v in now.items() if v != "signed in"]
                for name, page, _check in tabs:          # show the first tab the user still has to sign in on
                    if now.get(name) != "signed in":
                        try:
                            page.bring_to_front()
                        except Exception:
                            pass
                        break
                # one line listing the systems not signed in yet; the AI uses it for the red warning to the user
                print("WAITING: not signed in: " + ", ".join(waiting) + " (sign in on these tabs of the Chrome "
                      "window; the tabs stay open; run this script again to check)", flush=True)
                code = 3
                break
            time.sleep(3)
        if shared:
            ctx.browser.close()      # over CDP this only disconnects: Chrome and the tabs stay open
        else:
            print("NOTE: Chrome was started by Playwright (no project Chrome found); it closes with this script")
        return code


if __name__ == "__main__":
    sys.exit(main())
