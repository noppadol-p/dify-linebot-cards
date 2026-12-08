"""
Make sure .setup.env has a working OpenRouter API key.

    python scripts/openrouter_key.py

- If .env has OPENROUTER_API_KEY (the user's own key, e.g. with credits), use it.
- If OPENROUTER_API_KEY in .setup.env works, keep it (nothing else happens).
- Otherwise Chrome opens openrouter.ai (own profile, logins kept). The user signs
  in or signs up with their Google (Gmail) account once; the script then creates
  a key named "linebot-cards" on the Keys page and writes it to .setup.env.

A key without credits is fine: scripts/dify_setup.py then uses free models.
The key goes straight from the page into .setup.env and is never printed.
"""
import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

SETUP_ENV = ROOT / ".setup.env"
ENV_FILE = ROOT / ".env"
KEYS_URL = "https://openrouter.ai/settings/keys"
KEY_NAME = "linebot-cards"
KEY_RE = re.compile(r"sk-or-v1-[A-Za-z0-9]{32,}")


def key_status(key: str) -> str:
    """'ok', 'invalid' or 'unknown' (network problem) for an OpenRouter key."""
    if not key:
        return "invalid"
    req = urllib.request.Request("https://openrouter.ai/api/v1/key",
                                 headers={"Authorization": f"Bearer {key}", "User-Agent": "dify-linebot-cards-setup"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return "ok" if json.load(r).get("data") is not None else "invalid"
    except urllib.error.HTTPError as e:
        return "invalid" if e.code in (401, 403) else "unknown"
    except OSError:
        return "unknown"


def find_key(text: str):
    m = KEY_RE.search(text or "")
    return m.group(0) if m else None


SIGN_IN = re.compile(r"^\s*(sign in|log in|sign up|get started)\s*$", re.I)
from browser_util import CONSENT, GOOGLE_NAME as GOOGLE, ClickGuard, click_first as _click, \
    click_google_button, google_account_step, guarded  # noqa: E402


def auto_sign_in_step(page, guard=None) -> str:
    """One step of 'sign in / sign up with the first Google account'. Returns what was done.
    With a ClickGuard, the same button is never clicked again within its cooldown (avoids HTTP 429)."""
    done = google_account_step(page, guard)
    if done:
        return done
    url = page.url
    if "openrouter.ai" in url:
        # Clerk shows Google as an icon button (aria-label "Continue with Google")
        if guarded(guard, "openrouter-google", lambda: click_google_button(page)):
            return "openrouter: continue with Google"
        on_auth_page = "/sign-in" in url or "/sign-up" in url
        if not on_auth_page and guarded(guard, "openrouter-sign-in", lambda: (
                _click(page.get_by_role("button", name=SIGN_IN)) or _click(page.get_by_role("link", name=SIGN_IN)))):
            return "openrouter: opened sign in"
    return ""


def visible_sign_in(page) -> bool:
    for loc in (page.get_by_role("button", name=SIGN_IN), page.get_by_role("button", name=GOOGLE)):
        try:
            if loc.count() and loc.first.is_visible():
                return True
        except Exception:
            pass
    return False


def button_names(page):
    try:
        return [t.strip() for t in page.locator("button:visible, a[role=button]:visible").all_inner_texts() if t.strip()]
    except Exception:
        return []


CREATE_BUTTON = re.compile(r"(create( api)?|new) key", re.I)     # "New key" (2026-12), was "Create key"
EXPIRATION = "No expiration"     # the bot needs a key that does not run out
CREDIT_LIMIT = "$50"             # safety cap; free models cost nothing


def on_keys_page(url: str) -> bool:
    """The Keys page: /settings/keys, or /workspace-redirect/keys where it lands now."""
    return "openrouter.ai" in url and re.search(r"/keys/?(\?|#|$)", url) is not None


def _choose(page, dialog, combo_text: str, option: str) -> None:
    """Pick an option in a dialog dropdown (skipped when the dropdown is not there)."""
    combo = dialog.get_by_role("combobox").filter(has_text=re.compile(combo_text, re.I))
    if not combo.count():
        return
    combo.first.click()
    page.get_by_role("option", name=option, exact=True).first.click(timeout=10000)


def create_key(page, before_create=None) -> str:
    page.get_by_role("button", name=CREATE_BUTTON).first.click()
    dialog = page.get_by_role("dialog").first
    dialog.wait_for(timeout=15000)
    name_box = dialog.get_by_role("textbox").first
    name_box.fill(KEY_NAME)
    # required fields in the "Create API key" dialog
    _choose(page, dialog, r"expiration", EXPIRATION)
    _choose(page, dialog, r"credit limit", CREDIT_LIMIT)
    if before_create:
        before_create(page)          # picture of the filled form (no key on screen yet)
    dialog.get_by_role("button", name=re.compile(r"^create$", re.I)).last.click()
    for i in range(30):              # the new key is shown once
        key = read_shown_key(page, copy=i >= 3)
        if key:
            return key
        time.sleep(1)
    raise RuntimeError("the key was created but could not be read from the page")


def read_shown_key(page, copy: bool = False):
    """The new key: in the page text, in an input box, or (last) through its Copy button."""
    try:
        key = find_key(page.content()) or find_key(page.locator("body").inner_text(timeout=3000))
        if key:
            return key
        for box in page.locator("input, textarea").all():
            key = find_key(box.input_value(timeout=1000))
            if key:
                return key
        if copy:
            btn = page.get_by_role("button", name=re.compile(r"copy", re.I))
            if btn.count():
                btn.last.click()
                time.sleep(0.5)
                return find_key(page.evaluate("navigator.clipboard.readText()"))
    except Exception:
        pass
    return None


def delete_old_keys(page) -> int:
    """Delete keys named KEY_NAME from an earlier run (their secret cannot be read again)."""
    removed = 0
    for _ in range(10):
        rows = page.get_by_role("row").filter(has_text=re.compile(rf"\b{re.escape(KEY_NAME)}\b"))
        if not rows.count():
            break
        rows.first.get_by_role("button", name="Row actions").click()
        page.get_by_role("menuitem", name="Delete").click()
        confirm = page.get_by_role("alertdialog").or_(page.get_by_role("dialog")).first
        confirm.get_by_role("button", name=re.compile(r"^delete", re.I)).last.click()
        time.sleep(2)
        removed += 1
    return removed


IN_AUTH_FLOW = re.compile(r"/(sign-in|sign-up|sso-callback|oauth|callback|v1/oauth)", re.I)


def _alive(ctx) -> bool:
    try:
        ctx.cookies()
        return True
    except Exception:
        return False


def create_key_in_browser(timeout: int = 900) -> str:
    from playwright.sync_api import sync_playwright
    from browser_util import PageShots, close_chrome, launch_chrome, live_page, own_pages, save_cookies, snap

    shots = PageShots("openrouter")
    create = CREATE_BUTTON
    with sync_playwright() as pw:
        ctx = launch_chrome(pw)
        try:
            live_page(ctx).goto(KEYS_URL, wait_until="domcontentloaded")
            print("Chrome: OpenRouter is open; signing in / signing up with the first Google account...", flush=True)
            deadline, last, idle_since, dumped = time.time() + timeout, "", time.time(), False
            stable_url, stable_since = "", time.time()
            guard = ClickGuard()
            while time.time() < deadline:
                try:
                    if not _alive(ctx):
                        # the whole Chrome window was closed: open it again (saved cookies keep the login)
                        print("  Chrome was closed; opening it again", flush=True)
                        ctx = launch_chrome(pw)
                        live_page(ctx).goto(KEYS_URL, wait_until="domcontentloaded")
                        continue
                    page = live_page(ctx)
                    if guard.rate_limited(page):
                        # "too many requests": wait (60 s, 120 s, ...) instead of clicking again
                        guard.wait(lambda m: print(m, flush=True))
                        page.goto(KEYS_URL, wait_until="domcontentloaded")
                        continue
                    if page.url != stable_url:
                        stable_url, stable_since = page.url, time.time()
                    shots.new_screens(ctx)         # one picture of every new screen, before acting
                    # signed in and on the Keys page: create the key
                    if (on_keys_page(page.url) and page.get_by_role("button", name=create).count()
                            and not visible_sign_in(page)):
                        save_cookies(ctx)
                        print("  openrouter: signed in; creating the key " + KEY_NAME, flush=True)
                        try:
                            ctx.grant_permissions(["clipboard-read", "clipboard-write"],
                                                  origin="https://openrouter.ai")
                        except Exception:
                            pass
                        removed = delete_old_keys(page)
                        if removed:
                            print(f"  openrouter: deleted {removed} old key(s) named {KEY_NAME}", flush=True)
                            shots.action(page, "after-delete-old-key")
                        shots.action(page, "keys-page-before-create")
                        # no picture after Create: the new key is on screen
                        return create_key(page, lambda p: shots.action(p, "create-key-form-filled"))
                    # the next sign-in step on every tab (Google may use its own popup window)
                    acted = ""
                    for p in own_pages(ctx):
                        done = auto_sign_in_step(p, guard)
                        if done and not done.endswith("waiting for the user to sign in"):
                            shots.action(p, "after-" + done.split(": ", 1)[-1])
                        acted = done or acted
                    if acted:
                        idle_since = time.time()
                        if acted != last:
                            print("  " + acted, flush=True)
                            last = acted
                    elif ("openrouter.ai" in page.url and not on_keys_page(page.url)
                          and not IN_AUTH_FLOW.search(page.url) and time.time() - stable_since > 4
                          and not visible_sign_in(page)):
                        # signed in but landed on another page: go to Keys (never during the Google callback)
                        page.goto(KEYS_URL, wait_until="domcontentloaded")
                    elif time.time() - idle_since > 30 and not dumped:
                        print("  waiting; buttons on the page: " + ", ".join(button_names(page))[:400], flush=True)
                        print("  screenshot: " + snap(page, "openrouter-waiting"), flush=True)
                        dumped = True
                    save_cookies(ctx)
                except Exception as e:
                    # a tab closed or navigated while we used it: try again on the next round
                    if "closed" not in str(e) and "navigat" not in str(e).lower():
                        raise
                time.sleep(2)
            snap(live_page(ctx), "openrouter-timeout")
            raise TimeoutError("timed out waiting for the OpenRouter sign-in")
        finally:
            close_chrome(ctx)


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    from dify_setup import read_env
    from fetch_debug_key import update_env

    own = read_env(ENV_FILE).get("OPENROUTER_API_KEY", "").strip()
    if own:
        # the user's own key in .env (e.g. with credits) is always used first
        status = key_status(own)
        if status == "ok":
            print("OK: using the OpenRouter key from .env (key hidden)")
            return 0
        print("FAIL: OPENROUTER_API_KEY in .env " + ("does not work (check it on openrouter.ai/settings/keys)"
              if status == "invalid" else "could not be checked: no connection to openrouter.ai"))
        return 1
    current = read_env(SETUP_ENV).get("OPENROUTER_API_KEY", "")
    status = key_status(current) if current else "invalid"
    if status == "ok":
        print("OK: the OpenRouter key in .setup.env works (key hidden)")
        return 0
    if status == "unknown":
        print("FAIL: cannot reach openrouter.ai to check the key; check the internet and try again")
        return 1
    print("No working OpenRouter key in .setup.env: creating one in Chrome")
    try:
        key = create_key_in_browser()
    except Exception as e:
        print(f"FAIL: {e}")
        return 1
    update_env(SETUP_ENV, {"OPENROUTER_API_KEY": key})
    print("OK: saved OPENROUTER_API_KEY to .setup.env (key hidden); check: " + key_status(key))
    return 0


if __name__ == "__main__":
    sys.exit(main())
