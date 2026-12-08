"""
Shared Chrome launcher for the setup scripts (fetch_debug_key.py and the later
OpenRouter / Dify / LINE automation).

Uses the installed Google Chrome with its own persistent profile folder, so the
Google / Dify / OpenRouter / LINE sign-ins are remembered between runs and the
user's normal Chrome profile is never touched or taken over.

Chrome drops session cookies (no expiry) when it closes, so close_chrome() also
saves all cookies to <profile>/saved-cookies.json and launch_chrome() puts them
back: closing the browser between steps does not log the user out. That file
holds login cookies, so it stays in the profile folder, outside the repo.
"""
import json
import os
import re
import time
from pathlib import Path

DEFAULT_PROFILE = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".cache") / "dify-linebot-cards-chrome"


def launch_chrome(pw, profile: Path = DEFAULT_PROFILE):
    """Open Chrome (visible) with a dedicated persistent profile."""
    profile.mkdir(parents=True, exist_ok=True)
    try:
        ctx = pw.chromium.launch_persistent_context(
            str(profile), channel="chrome", headless=False, viewport=None,
            # Google sign-in refuses browsers that announce automation
            ignore_default_args=["--enable-automation"],
            args=["--disable-blink-features=AutomationControlled"],
        )
    except Exception as e:
        msg = str(e)
        if "ProcessSingleton" in msg or "user data directory is already in use" in msg.lower():
            raise RuntimeError(f"the browser profile {profile} is in use by another window; "
                               "close that window or pass --profile <new folder>") from e
        raise RuntimeError("cannot open Google Chrome. Install Chrome from google.com/chrome "
                           f"(or run: python -m playwright install chrome). Details: {msg.splitlines()[0]}") from e
    restore_cookies(ctx, profile)
    return ctx


def _cookie_file(profile: Path) -> Path:
    return profile / "saved-cookies.json"


def restore_cookies(ctx, profile: Path) -> int:
    """Add back cookies saved by close_chrome(); expired ones are skipped."""
    import time
    path = _cookie_file(profile)
    try:
        cookies = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return 0
    now = time.time()
    keep = [c for c in cookies if isinstance(c, dict) and (c.get("expires", -1) in (-1, None) or c["expires"] > now)]
    if keep:
        try:
            ctx.add_cookies(keep)
        except Exception:
            return 0
    return len(keep)


def save_cookies(ctx, profile: Path = DEFAULT_PROFILE) -> bool:
    """Save all cookies (also session ones). Call it while waiting too, in case the user closes Chrome."""
    try:
        cookies = ctx.cookies()
    except Exception:
        return False  # the window is already closed: keep the last saved file
    _cookie_file(profile).write_text(json.dumps(cookies), encoding="utf-8")
    return True


def close_chrome(ctx, profile: Path = DEFAULT_PROFILE) -> None:
    """Save the cookies, then close Chrome."""
    save_cookies(ctx, profile)
    try:
        ctx.close()
    except Exception:
        pass


def live_page(ctx):
    """Return an open page of the context, opening a new one if the user closed them all."""
    pages = [p for p in ctx.pages if not p.is_closed()]
    return pages[-1] if pages else ctx.new_page()


# ── sign in with Google (shared by the OpenRouter and Dify steps) ──

GOOGLE_NAME = re.compile(r"(continue|sign in|sign up|log in|login) with google|^google$", re.I)
CONSENT = re.compile(r"^\s*(continue|allow|ดำเนินการต่อ|อนุญาต)\s*$", re.I)


def click_first(locator) -> bool:
    try:
        if locator.count() and locator.first.is_visible():
            locator.first.click(timeout=5000)
            return True
    except Exception:
        pass
    return False


def click_last(locator) -> bool:
    try:
        n = locator.count()
        if n:
            locator.nth(n - 1).click(timeout=5000)
            return True
    except Exception:
        pass
    return False


class ClickGuard:
    """Stops sign-in loops from hammering a site (too many clicks -> HTTP 429).

    The same action may run at most `max_tries` times per run and not again within
    `cooldown` seconds. When a page says it is rate limited, wait(): 60 s, then 120 s, ...
    """

    def __init__(self, cooldown: float = 45, max_tries: int = 3, clock=time.time, sleep=time.sleep):
        self.cooldown, self.max_tries, self.clock, self.sleep = cooldown, max_tries, clock, sleep
        self.last, self.tries, self.backoff = {}, {}, 60

    def allow(self, action: str) -> bool:
        now = self.clock()
        if self.tries.get(action, 0) >= self.max_tries or now - self.last.get(action, -1e9) < self.cooldown:
            return False
        self.last[action], self.tries[action] = now, self.tries.get(action, 0) + 1
        return True

    def rate_limited(self, page) -> bool:
        try:
            title = (page.title() or "").lower()
            text = page.locator("body").inner_text(timeout=2000)[:3000].lower()
        except Exception:
            return False
        return "429" in title or "too many requests" in text or "rate limit" in text

    def wait(self, say=print) -> None:
        say(f"  the site says too many requests (429): waiting {self.backoff} s before trying again")
        self.sleep(self.backoff)
        self.backoff = min(self.backoff * 2, 600)
        self.last.clear()


def _ok(guard, action: str) -> bool:
    return guard is None or guard.allow(action)


def google_account_step(page, guard=None) -> str:
    """On accounts.google.com: pick the first Gmail account, then confirm. '' if not on Google.

    The account chooser lists the accounts already signed in to this Chrome profile. If there
    is none, Google asks for email and password: the user types them once (never the script).
    """
    if "accounts.google.com" not in page.url:
        return ""
    chooser = page.locator("[data-identifier]")
    if chooser.count() and _ok(guard, "google-account") and click_first(chooser):
        return "google: picked the first account"
    consent = page.get_by_role("button", name=CONSENT)
    if consent.count() and _ok(guard, "google-consent") and click_first(consent):
        return "google: confirmed"
    return "google: waiting for the user to sign in"


def click_google_button(page) -> bool:
    """A 'Continue with Google' button: text, aria-label or an icon button; the top-most one wins."""
    return (click_last(page.locator('button[aria-label*="Google" i]:visible'))
            or click_first(page.get_by_role("button", name=GOOGLE_NAME))
            or click_first(page.get_by_role("link", name=GOOGLE_NAME))
            or click_last(page.locator("button:visible, a:visible", has_text=re.compile(r"google", re.I))))
