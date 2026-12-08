"""
Talk to the Dify console API with the login of a Chrome window.

Opens Dify in Chrome (scripts/browser_util.py: own profile, logins kept). The user
signs in once (Google is fine); afterwards every call goes through that browser's
cookies with the X-CSRF-Token header the console requires on every request.

Used by scripts/dify_setup.py. Never prints credentials.
"""
import json
import re
import time
from typing import Any, Dict, Optional

CSRF_COOKIES = ("__Host-csrf_token", "csrf_token")
_PREFIX_RE = re.compile(r"^(https?://[^/]+(?:/[^?#]*?)?/console/api)(?:/|$)")


class DifyError(RuntimeError):
    def __init__(self, status: int, path: str, body: str):
        self.status, self.path, self.body = status, path, body
        try:
            msg = json.loads(body).get("message") or body
        except (ValueError, AttributeError):
            msg = body
        super().__init__(f"{path} -> HTTP {status}: {str(msg)[:300]}")


def console_prefix(url: str) -> Optional[str]:
    """'https://x.ai/console/api/account/profile' -> 'https://x.ai/console/api'."""
    m = _PREFIX_RE.match(url or "")
    return m.group(1) if m else None


class Console:
    """Minimal console API client on top of a Playwright BrowserContext."""

    def __init__(self, ctx, prefix: str, retries: int = 6, wait: int = 60, sleep=time.sleep):
        self.ctx, self.prefix = ctx, prefix.rstrip("/")
        self.retries, self.wait, self.sleep = retries, wait, sleep

    def _csrf(self) -> str:
        return next((c["value"] for c in self.ctx.cookies() if c["name"] in CSRF_COOKIES), "")

    def call(self, method: str, path: str, body: Any = None, params: Optional[Dict] = None,
             multipart: Optional[Dict] = None, ok=(200, 201, 202, 204), timeout: float = 120_000):
        kwargs: Dict[str, Any] = {"method": method, "headers": {"X-CSRF-Token": self._csrf()}, "timeout": timeout}
        if params:
            kwargs["params"] = {k: v for k, v in params.items() if v is not None}
        if multipart is not None:
            kwargs["multipart"] = multipart
        elif body is not None:
            kwargs["data"] = json.dumps(body)
            kwargs["headers"]["Content-Type"] = "application/json"
        for attempt in range(self.retries + 1):
            resp = self.ctx.request.fetch(self.prefix + path, **kwargs)
            text = resp.text()
            if resp.status in (403, 429) and "rate limit" in text.lower() and attempt < self.retries:
                # the plan's request limit (e.g. knowledge on the free Dify Cloud plan): wait, then again
                print(f"  Dify rate limit of this plan: waiting {self.wait} s, then trying again", flush=True)
                self.sleep(self.wait)
                continue
            break
        if resp.status not in ok:
            raise DifyError(resp.status, path, text)
        if not text.strip():
            return {}
        try:
            return json.loads(text)
        except ValueError:
            return {"_raw": text}

    def get(self, path, **kw):
        return self.call("GET", path, **kw)

    def post(self, path, body=None, **kw):
        return self.call("POST", path, body=body if body is not None else {}, **kw)

    def delete(self, path, body=None, **kw):
        return self.call("DELETE", path, body=body, **kw)

    def patch(self, path, body=None, **kw):
        return self.call("PATCH", path, body=body, **kw)

    def upload(self, path: str, field: str, filename: str, data: bytes, mime: str, params=None):
        return self.call("POST", path, params=params,
                         multipart={field: {"name": filename, "mimeType": mime, "buffer": data}})


LOCALE_COOKIE = "locale"     # Dify 網頁的介面語言取自這個 cookie，沒有時用瀏覽器語言（本專案的 Chrome 是 en-US）
DEFAULT_LANGUAGE = "th-TH"   # 使用者與手冊都是泰文


def default_language(ctx, dify_url: str) -> None:
    """登入前還不知道帳號語言：先用 DEFAULT_LANGUAGE，讓登入畫面（手冊截圖）也是泰文；登入後改成帳號的語言。"""
    from urllib.parse import urlparse
    host = urlparse(dify_url).hostname or ""
    if host and not any(c["name"] == LOCALE_COOKIE and host.endswith(c["domain"].lstrip(".")) for c in ctx.cookies()):
        ctx.add_cookies([{"name": LOCALE_COOKIE, "value": DEFAULT_LANGUAGE, "domain": host, "path": "/"}])


def use_account_language(ctx, dify_url: str, language: Optional[str]) -> bool:
    """讓 Dify 選單用帳號設定的語言（例如 th-TH），與使用者平常看到的一樣，截圖也一致。
    只改 Dify 網域的 cookie，不改 Chrome 語言（Google / OpenRouter / LINE 的按鈕文字不變）。"""
    from urllib.parse import urlparse
    from browser_util import own_pages
    if not language:
        return False
    host = urlparse(dify_url).hostname or ""
    if any(c["name"] == LOCALE_COOKIE and c["value"] == language and host.endswith(c["domain"].lstrip("."))
           for c in ctx.cookies()):
        return False
    ctx.add_cookies([{"name": LOCALE_COOKIE, "value": language, "domain": host, "path": "/"}])
    for page in own_pages(ctx):
        if host and host in page.url:
            try:
                page.reload(wait_until="domcontentloaded")
            except Exception:
                pass
    print(f"  Dify menus: {language} (the account's language)", flush=True)
    return True


def open_console(ctx, dify_url: str, timeout: int = 600, auto_login: bool = False) -> Console:
    """Open Dify in the browser and wait until the user is signed in; return a Console.

    Dify 不自動登入（auto_login=False，使用者決定）：START.MD 先檢查 LINE 與 Dify 都已登入才開始安裝；
    若中途登出，這裡只等待使用者在 Chrome 裡自己登入，不點 Google 按鈕。"""
    from browser_util import ClickGuard, PageShots, click_google_button, google_account_step, guarded, live_page, \
        own_pages, save_cookies

    prefixes = []

    def remember(request):
        p = console_prefix(request.url)
        if p and p not in prefixes:
            prefixes.append(p)

    ctx.on("request", remember)
    default_language(ctx, dify_url)
    start = dify_url.rstrip("/") + "/apps"
    live_page(ctx).goto(start, wait_until="domcontentloaded")
    print("Chrome: Dify is open; " + ("signing in with the first Google account if needed..." if auto_login else
          "waiting until Dify is signed in (no automatic sign-in: sign in yourself in the Dify tab, "
          "or run the START.MD check)"), flush=True)
    told = False
    deadline, last, guard = time.time() + timeout, "", ClickGuard()
    shots = PageShots("dify-signin")
    while time.time() < deadline:
        shots.new_screens(ctx)
        # not signed in yet: click "Continue with Google" / pick the first Gmail account ourselves
        # (each button at most once per 45 s, 3 times per run; wait on "too many requests")
        for page in (own_pages(ctx) if auto_login else []):
            try:
                if guard.rate_limited(page):
                    guard.wait(lambda m: print(m, flush=True))
                    continue
                done = google_account_step(page, guard)
                if not done and "/signin" in page.url and guarded(guard, "dify-google", lambda: click_google_button(page)):
                    done = "dify: continue with Google"
            except Exception:
                done = ""
            if done and done != last:
                print("  " + done, flush=True)
                last = done
        for prefix in list(prefixes):
            con = Console(ctx, prefix)
            try:
                profile = con.get("/account/profile")
                use_account_language(ctx, dify_url, profile.get("interface_language"))
                save_cookies(ctx)
                return con
            except DifyError:
                pass
        if not auto_login and not told and any("/signin" in pg.url for pg in own_pages(ctx)):
            print("WAITING FOR USER: Dify is not signed in - sign in on the Dify tab of the project Chrome", flush=True)
            told = True
        if not own_pages(ctx):
            live_page(ctx).goto(start, wait_until="domcontentloaded")
        save_cookies(ctx)
        time.sleep(2)
    raise TimeoutError("timed out waiting for the Dify sign-in")
