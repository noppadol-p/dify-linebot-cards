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
