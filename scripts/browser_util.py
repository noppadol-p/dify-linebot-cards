"""
Shared Chrome launcher for the setup scripts (fetch_debug_key.py and the later
OpenRouter / Dify / LINE automation).

Uses the installed Google Chrome with its own persistent profile folder, so the
Google / Dify / OpenRouter / LINE sign-ins are remembered between runs and the
user's normal Chrome profile is never touched or taken over.

The project Chrome is started as its own process listening on 127.0.0.1:CDP_PORT (9333); every
setup script connects to it and works in its own tab, so independent tasks (Dify indexing and
the LINE settings, for example) run at the same time in one Chrome with one profile.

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


CDP_PORT = int(os.environ.get("SETUP_CHROME_PORT") or 9333)   # the project Chrome listens here (localhost only)
_OWN: dict = {}       # id(ctx) -> the tabs this process opened (other scripts share the same Chrome)
_STARTED: set = set()  # id(ctx) of the Chrome this process started


def chrome_exe() -> str:
    """Path of the installed Google Chrome, or '' if not found."""
    import shutil
    env = os.environ
    candidates = [
        Path(env.get("PROGRAMFILES", r"C:\Program Files")) / "Google/Chrome/Application/chrome.exe",
        Path(env.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)")) / "Google/Chrome/Application/chrome.exe",
        Path(env.get("LOCALAPPDATA", "")) / "Google/Chrome/Application/chrome.exe",
        Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
    ]
    for c in candidates:
        if str(c) and c.is_file():
            return str(c)
    return shutil.which("google-chrome") or shutil.which("google-chrome-stable") or shutil.which("chrome") or ""


def _port_open(port: int) -> bool:
    import socket
    with socket.socket() as sock:
        sock.settimeout(0.5)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def _start_chrome(profile: Path, port: int) -> bool:
    """Start the project Chrome as its own process (it outlives the script), listening on `port`,
    so every setup script (Dify, LINE, OpenRouter) can work in it at the same time, each in its own tab."""
    import subprocess
    exe = chrome_exe()
    if not exe:
        return False
    flags = 0x00000008 | 0x00000200 if os.name == "nt" else 0   # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    args = [exe, f"--user-data-dir={profile}", f"--remote-debugging-port={port}",
            "--remote-debugging-address=127.0.0.1", "--no-first-run", "--no-default-browser-check", "about:blank"]
    # Claude Desktop / Claude Code end every process of a command when it finishes (a Windows job):
    # CREATE_BREAKAWAY_FROM_JOB keeps Chrome open for the user to sign in; without it the window closes
    for extra in ((0x01000000, 0) if os.name == "nt" else (0,)):
        try:
            subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             creationflags=flags | extra, start_new_session=os.name != "nt")
            break
        except OSError:          # the job does not allow breakaway: start it the old way
            continue
    for _ in range(60):
        if _port_open(port):
            return True
        time.sleep(0.5)
    return False


def launch_chrome(pw, profile: Path = DEFAULT_PROFILE, port: int = None):
    """Open the project Chrome (visible, its own profile) and a tab for this script.

    If the project Chrome is already open (another setup task is using it), this script joins it
    in a new tab instead of failing: tasks that do not wait for each other run side by side."""
    profile.mkdir(parents=True, exist_ok=True)
    port = port or CDP_PORT
    started = False
    if not _port_open(port):
        try:
            started = _start_chrome(profile, port)
        except OSError:
            started = False
    if _port_open(port):
        browser = pw.chromium.connect_over_cdp(f"http://127.0.0.1:{port}")
        ctx = browser.contexts[0] if browser.contexts else browser.new_context()
        if started:
            _STARTED.add(id(ctx))
            restore_cookies(ctx, profile)
        _OWN[id(ctx)] = []
        blank = [p for p in ctx.pages if p.url == "about:blank"] if started else []
        _track(ctx, blank[0] if blank else ctx.new_page())     # a tab of our own, never another script's
        return ctx
    # no Chrome found to start: Playwright's own launch (one script at a time)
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
    _STARTED.add(id(ctx))
    restore_cookies(ctx, profile)
    return ctx


def _track(ctx, page):
    """Remember a tab as ours; popups it opens (Google sign-in) are ours too."""
    own = _OWN.setdefault(id(ctx), [])
    if page not in own:
        own.append(page)
        try:
            page.on("popup", lambda p: _track(ctx, p))
        except Exception:
            pass
    return page


def open_tabs(port: int = None) -> list:
    """URLs of all real tabs in the project Chrome (every script's), from Chrome itself.
    Unsure -> a dummy entry, so Chrome is never closed under another script."""
    import urllib.request
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port or CDP_PORT}/json/list", timeout=3) as r:
            targets = json.loads(r.read().decode("utf-8"))
    except Exception:
        return ["?"]
    return [t.get("url", "") for t in targets
            if t.get("type") == "page" and t.get("url") not in ("about:blank", "chrome://newtab/")]


def own_pages(ctx) -> list:
    """The open tabs of this script (all tabs when Chrome is not shared)."""
    if id(ctx) not in _OWN:
        return [p for p in ctx.pages if not p.is_closed()]
    return [p for p in _OWN[id(ctx)] if not p.is_closed()]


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
    """Save the cookies and close this script's tabs; the shared Chrome itself stays open."""
    save_cookies(ctx, profile)
    try:
        if id(ctx) in _OWN:
            # Chrome stays open until the whole setup is done (quit_chrome() at the end):
            # close our tabs, but keep one blank tab if ours is the last one (closing it would close Chrome)
            for page in own_pages(ctx):
                if len([p for p in ctx.pages if not p.is_closed()]) > 1:
                    page.close()
                else:
                    page.goto("about:blank")
            _OWN.pop(id(ctx), None)
            ctx.browser.close() if ctx.browser else None    # only disconnects this script
        else:
            ctx.close()
    except Exception:
        pass


def quit_chrome(port: int = None) -> bool:
    """Close the project Chrome (cookies first) when the whole setup is done. False if it was not open."""
    if not _port_open(port or CDP_PORT):
        return False
    from playwright.sync_api import sync_playwright
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.connect_over_cdp(f"http://127.0.0.1:{port or CDP_PORT}")
            if browser.contexts:
                save_cookies(browser.contexts[0])
            browser.new_browser_cdp_session().send("Browser.close")
        return True
    except Exception:
        return False


def live_page(ctx):
    """An open tab of this script, opening a new one if the user closed them all."""
    pages = own_pages(ctx)
    return pages[-1] if pages else _track(ctx, ctx.new_page())


# ── screenshots of every step (for the manual, the master prompt and troubleshooting) ──

SHOTS = Path(__file__).resolve().parent.parent / "screenshot" / "setup"


SECRET_ON_PAGE = re.compile(r"sk-or-v1-[A-Za-z0-9]{20,}|app-[A-Za-z0-9]{20,}")


# LINE channel secret (32 hex) and long channel access tokens: only looked for in the visible text
# (the HTML has long base64 images); a picture of such a page is skipped unless it was masked
VISIBLE_SECRET = re.compile(r"\b[0-9a-f]{32}\b|[A-Za-z0-9+/=]{100,}")


def secret_on_page(page) -> bool:
    """A key/token in the HTML, the visible text or any input box. Unsure -> True (no picture)."""
    try:
        text = page.locator("body").inner_text(timeout=3000)
        if SECRET_ON_PAGE.search(page.content()) or SECRET_ON_PAGE.search(text) or VISIBLE_SECRET.search(text):
            return True
        return any(SECRET_ON_PAGE.search(b.input_value(timeout=1000) or "")
                   for b in page.locator("input, textarea").all())
    except Exception:
        return True


def shots_dir() -> Path:
    """screenshot/setup/<run>/: auto_setup sets SETUP_RUN so all tasks of one run share a folder."""
    return SHOTS / (os.environ.get("SETUP_RUN") or "manual")


# hides LINE channel secrets (32 hex), long access tokens and API keys on the page before a picture
MASK_JS = r"""() => {
  const re = /sk-or-v1-[A-Za-z0-9]{20,}|app-[A-Za-z0-9]{20,}|\b[0-9a-f]{32}\b|[A-Za-z0-9+\/=]{100,}/g;
  let n = 0;
  const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  const nodes = [];
  while (walk.nextNode()) nodes.push(walk.currentNode);
  for (const t of nodes) {
    if (re.test(t.nodeValue)) { t.nodeValue = t.nodeValue.replace(re, "••••••••(hidden)"); n++; }
    re.lastIndex = 0;
  }
  for (const el of document.querySelectorAll("input, textarea")) {
    if (re.test(el.value || "")) { el.value = "••••••••(hidden)"; n++; }
    re.lastIndex = 0;
  }
  return n;
}"""


def mask_secrets(page) -> int:
    """Replace secrets shown on the page with dots (only in this browser view; nothing is saved).
    Returns how many were hidden, or -1 if it could not run."""
    try:
        return int(page.evaluate(MASK_JS) or 0)
    except Exception:
        return -1


LOADING = "[class*='animate-pulse'], [class*='skeleton' i]"   # Dify's grey placeholder boxes


def wait_ready(page, selector: str = "", timeout: float = 30) -> bool:
    """Wait until the page has finished drawing, so a picture for the manual shows the result and not
    grey placeholder boxes or a spinner: network quiet, no placeholder boxes left, and `selector`
    (e.g. the workflow nodes, the document rows) visible when given. Never raises; False = timed out."""
    end = time.time() + timeout
    try:
        page.wait_for_load_state("networkidle", timeout=min(10000, int(timeout * 1000)))
    except Exception:
        pass
    ok = False
    while time.time() < end:
        try:
            drawn = not selector or page.locator(selector).count() > 0
            if drawn and page.locator(LOADING).count() == 0:
                ok = True
                break
        except Exception:
            pass
        time.sleep(0.5)
    time.sleep(1)                 # last animations
    return ok


def snap(page, label: str, mask: bool = False) -> str:
    """Save a numbered screenshot (001-label.png ...). Never fails the setup.
    mask=True first hides secrets shown on the page (LINE channel secret / token pages);
    otherwise a page that shows a key is never captured."""
    try:
        if mask and mask_secrets(page) < 0:
            return ""
        if secret_on_page(page):
            return ""          # a key/token is visible: never put it in a picture
        try:
            page.wait_for_load_state("load", timeout=5000)
        except Exception:
            pass
        folder = shots_dir()
        folder.mkdir(parents=True, exist_ok=True)
        n = len(list(folder.glob("*.png"))) + 1
        name = re.sub(r"[^\w.-]+", "-", label).strip("-")[:60] or "step"
        path = folder / f"{n:03d}-{name}.png"
        page.screenshot(path=str(path))
        try:
            title = page.title()
        except Exception:
            title = ""
        journal(label, url=page.url, title=title, shot=path.name)
        return str(path)
    except Exception:
        return ""


def journal(what: str, url: str = "", title: str = "", shot: str = "") -> None:
    """One line in screenshot/setup/<run>/journal.md: time, task, what happened, page, picture.
    Used to write the full user manual later. Never pass secrets here."""
    try:
        folder = shots_dir()
        folder.mkdir(parents=True, exist_ok=True)
        f = folder / "journal.md"
        if not f.exists():
            f.write_text("# Setup journal\n\n| time | task | step | page | screenshot |\n|---|---|---|---|---|\n",
                         encoding="utf-8")
        page = " ".join(x for x in (title.replace("|", "/"), f"<{url.split('?')[0]}>" if url else "") if x)
        pic = f"![{shot}]({shot})" if shot else ""
        with open(f, "a", encoding="utf-8") as out:
            out.write(f"| {time.strftime('%H:%M:%S')} | {os.environ.get('SETUP_TASK', '')} | "
                      f"{what.replace('|', '/')} | {page} | {pic} |\n")
    except Exception:
        pass


class PageShots:
    """Take one picture of every new screen (per tab and URL) and after every action."""

    def __init__(self, prefix: str):
        self.prefix, self.seen = prefix, set()

    def new_screens(self, ctx) -> None:
        for page in own_pages(ctx):
            url = page.url.split("#")[0]
            if url and url != "about:blank" and url not in self.seen:
                self.seen.add(url)
                host_path = re.sub(r"^https?://(www\.)?", "", url.split("?")[0]).rstrip("/")
                snap(page, f"{self.prefix}-{host_path}")

    def action(self, page, what: str) -> None:
        snap(page, f"{self.prefix}-{what}")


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

    def ready(self, action: str) -> bool:
        return (self.tries.get(action, 0) < self.max_tries
                and self.clock() - self.last.get(action, -1e9) >= self.cooldown)

    def mark(self, action: str) -> None:
        self.last[action], self.tries[action] = self.clock(), self.tries.get(action, 0) + 1

    def allow(self, action: str) -> bool:
        if not self.ready(action):
            return False
        self.mark(action)
        return True

    def click(self, action: str, do) -> bool:
        """Run do() (a click) if allowed; only a click that happened counts as a try."""
        if not self.ready(action):
            return False
        ok = bool(do())
        if ok:
            self.mark(action)
        return ok

    def rate_limited(self, page) -> bool:
        try:
            title = (page.title() or "").lower()
            text = page.locator("body").inner_text(timeout=2000)[:3000].lower()
        except Exception:
            return False
        # only a real error page: normal pages (e.g. OpenRouter docs) mention "rate limits" too
        return "429" in title or "too many requests" in text

    def wait(self, say=print) -> None:
        say(f"  the site says too many requests (429): waiting {self.backoff} s before trying again")
        self.sleep(self.backoff)
        self.backoff = min(self.backoff * 2, 600)
        self.last.clear()


def guarded(guard, action: str, do) -> bool:
    """Click through the guard (or straight away without one)."""
    return bool(do()) if guard is None else guard.click(action, do)


def google_account_step(page, guard=None) -> str:
    """On accounts.google.com: pick the first Gmail account, then confirm. '' if not on Google.

    The account chooser lists the accounts already signed in to this Chrome profile. If there
    is none, Google asks for email and password: the user types them once (never the script).
    """
    if "accounts.google.com" not in page.url:
        return ""
    chooser = page.locator("[data-identifier]")
    if chooser.count() and guarded(guard, "google-account", lambda: click_first(chooser)):
        return "google: picked the first account"
    consent = page.get_by_role("button", name=CONSENT)
    if consent.count() and guarded(guard, "google-consent", lambda: click_first(consent)):
        return "google: confirmed"
    return "google: waiting for the user to sign in"


def click_google_button(page) -> bool:
    """A 'Continue with Google' button: text, aria-label or an icon button; the top-most one wins."""
    return (click_last(page.locator('button[aria-label*="Google" i]:visible'))
            or click_first(page.get_by_role("button", name=GOOGLE_NAME))
            or click_first(page.get_by_role("link", name=GOOGLE_NAME))
            or click_last(page.locator("button:visible, a:visible", has_text=re.compile(r"google", re.I))))
