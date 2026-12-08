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

    def __init__(self, ctx, prefix: str):
        self.ctx, self.prefix = ctx, prefix.rstrip("/")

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
        resp = self.ctx.request.fetch(self.prefix + path, **kwargs)
        text = resp.text()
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


def open_console(ctx, dify_url: str, timeout: int = 600) -> Console:
    """Open Dify in the browser and wait until the user is signed in; return a Console."""
    from browser_util import ClickGuard, click_google_button, google_account_step, live_page, save_cookies

    prefixes = []

    def remember(request):
        p = console_prefix(request.url)
        if p and p not in prefixes:
            prefixes.append(p)

    ctx.on("request", remember)
    start = dify_url.rstrip("/") + "/apps"
    live_page(ctx).goto(start, wait_until="domcontentloaded")
    print("Chrome: Dify is open; signing in with the first Google account if needed...", flush=True)
    deadline, last, guard = time.time() + timeout, "", ClickGuard()
    while time.time() < deadline:
        # not signed in yet: click "Continue with Google" / pick the first Gmail account ourselves
        # (each button at most once per 45 s, 3 times per run; wait on "too many requests")
        for page in [p for p in ctx.pages if not p.is_closed()]:
            try:
                if guard.rate_limited(page):
                    guard.wait(lambda m: print(m, flush=True))
                    continue
                done = google_account_step(page, guard)
                if not done and "/signin" in page.url and guard.allow("dify-google") and click_google_button(page):
                    done = "dify: continue with Google"
            except Exception:
                done = ""
            if done and done != last:
                print("  " + done, flush=True)
                last = done
        for prefix in list(prefixes):
            con = Console(ctx, prefix)
            try:
                con.get("/account/profile")
                save_cookies(ctx)
                return con
            except DifyError:
                pass
        if not [p for p in ctx.pages if not p.is_closed()]:
            live_page(ctx).goto(start, wait_until="domcontentloaded")
        save_cookies(ctx)
        time.sleep(2)
    raise TimeoutError("timed out waiting for the Dify sign-in")
