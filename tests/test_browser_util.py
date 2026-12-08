"""
Tests for scripts/browser_util.py (no browser opened): cookies (including session cookies) are saved before the browser closes,
restored on the next start with expired ones skipped; if the user already closed the browser, the previous file is kept.
"""
import json
import time

from scripts import browser_util as bu


class FakeCtx:
    def __init__(self, cookies=None, closed=False):
        self._cookies, self.closed, self.added = cookies or [], closed, []

    def cookies(self):
        if self.closed:
            raise RuntimeError("Target page, context or browser has been closed")
        return self._cookies

    def add_cookies(self, cookies):
        self.added.extend(cookies)

    def close(self):
        self.closed = True


SESSION = {"name": "sid", "value": "s", "domain": "cloud.dify.ai", "path": "/", "expires": -1}
LASTING = {"name": "g", "value": "x", "domain": ".google.com", "path": "/", "expires": time.time() + 3600}
EXPIRED = {"name": "old", "value": "o", "domain": "x.com", "path": "/", "expires": time.time() - 10}


def test_close_saves_session_cookies_and_launch_restores_them(tmp_path):
    ctx = FakeCtx([SESSION, LASTING, EXPIRED])
    bu.close_chrome(ctx, tmp_path)
    assert ctx.closed
    new = FakeCtx()
    assert bu.restore_cookies(new, tmp_path) == 2
    assert {c["name"] for c in new.added} == {"sid", "g"}


def test_closed_browser_keeps_last_saved_cookies(tmp_path):
    bu.save_cookies(FakeCtx([SESSION]), tmp_path)
    assert bu.save_cookies(FakeCtx(closed=True), tmp_path) is False
    bu.close_chrome(FakeCtx(closed=True), tmp_path)       # does not raise
    saved = json.loads((tmp_path / "saved-cookies.json").read_text(encoding="utf-8"))
    assert saved == [SESSION]


def test_restore_without_file_or_with_bad_file(tmp_path):
    assert bu.restore_cookies(FakeCtx(), tmp_path) == 0
    (tmp_path / "saved-cookies.json").write_text("not json", encoding="utf-8")
    assert bu.restore_cookies(FakeCtx(), tmp_path) == 0


def test_default_profile_is_not_the_users_chrome_profile():
    assert bu.DEFAULT_PROFILE.name == "dify-linebot-cards-chrome"
    assert "Google" not in bu.DEFAULT_PROFILE.parts


def test_click_guard_limits_repeats_and_backs_off():
    now = [1000.0]
    slept = []
    g = bu.ClickGuard(cooldown=45, max_tries=3, clock=lambda: now[0], sleep=slept.append)
    assert g.allow("google") and not g.allow("google")          # no re-click within 45 seconds
    now[0] += 46
    assert g.allow("google")
    now[0] += 46
    assert g.allow("google")
    now[0] += 46
    assert not g.allow("google")                                # at most 3 times per run
    assert g.allow("other")
    g.wait(say=lambda m: None)
    g.wait(say=lambda m: None)
    assert slept == [60, 120]                                   # wait time doubles on 429


def test_click_guard_counts_only_clicks_that_happened():
    now = [0.0]
    g = bu.ClickGuard(cooldown=45, clock=lambda: now[0])
    assert not g.click("sign-in", lambda: False)     # page not loaded yet: does not count as a click
    assert g.click("sign-in", lambda: True)          # can retry right away
    assert not g.click("sign-in", lambda: True)      # cooldown starts only after a real click


def test_shared_chrome_tabs_are_per_script(monkeypatch):
    """Several setup scripts share one Chrome: each script sees and closes only its own tabs."""
    class P:
        def __init__(self, url="about:blank"):
            self.url, self.closed = url, False

        def is_closed(self):
            return self.closed

        def on(self, *a):
            pass

    class Ctx:
        pages = [P("https://cloud.dify.ai/apps")]      # another script's tab

        def new_page(self):
            page = P()
            self.pages.append(page)
            return page

    ctx = Ctx()
    bu._OWN[id(ctx)] = []
    mine = bu.live_page(ctx)
    assert mine is not Ctx.pages[0] and bu.own_pages(ctx) == [mine]
    bu._OWN.pop(id(ctx))


def test_open_tabs_unsure_keeps_chrome(monkeypatch):
    # Chrome cannot be asked: never treat it as empty
    assert bu.open_tabs(port=1) == ["?"]


def test_dify_menus_use_the_account_language():
    # Dify reads the locale cookie only on the first load and then deletes it; other pages use the browser language (this project's Chrome is en-US).
    # So requests to the Dify domain send Accept-Language, and navigator.language is also set to the account language (manual screenshots are in Thai)
    from scripts import dify_console as dc

    class Ctx:
        def __init__(self):
            self.jar, self.scripts, self.routes, self.pages = [], [], [], []

        def cookies(self):
            return list(self.jar)

        def add_cookies(self, cs):
            self.jar += cs

        def add_init_script(self, js):
            self.scripts.append(js)

        def route(self, pattern, handler):
            self.routes.append((pattern, handler))

    ctx = Ctx()
    assert dc.use_account_language(ctx, "https://cloud.dify.ai", "th-TH") is True
    assert ctx.jar == [{"name": "locale", "value": "th-TH", "domain": "cloud.dify.ai", "path": "/"}]
    assert [p for p, _ in ctx.routes] == ["https://cloud.dify.ai/**"]        # only the Dify site
    assert "'cloud.dify.ai'" in ctx.scripts[0] and "'th-TH'" in ctx.scripts[0]

    class Route:
        class request:
            headers = {"accept-language": "en-US,en;q=0.9", "x": "1"}

        def continue_(self, headers):
            self.sent = headers

    r = Route()
    ctx.routes[0][1](r)
    assert r.sent == {"accept-language": "th-TH,th;q=0.9", "x": "1"}
    assert dc.use_account_language(ctx, "https://cloud.dify.ai", "th-TH") is False     # already set
    assert dc.use_account_language(ctx, "https://cloud.dify.ai", None) is False
    assert len(ctx.routes) == 1
    assert dc.DEFAULT_LANGUAGE == "th-TH"
    fresh = Ctx()
    dc.default_language(fresh, "https://cloud.dify.ai")
    assert fresh._dify_language == "th-TH" and len(fresh.routes) == 1


def test_dify_is_never_signed_in_automatically():
    # User's decision: Dify is not signed in automatically; START.MD checks first, and setup only waits for the user to sign in
    import inspect
    from scripts import dify_console as dc, dify_setup as ds
    assert inspect.signature(dc.open_console).parameters["auto_login"].default is False
    assert "auto_login" not in inspect.getsource(ds.main)


def test_a_visible_line_secret_means_no_picture():
    # Do not take a screenshot while an unmasked LINE Channel secret (32 hex digits) or a long token is on screen
    from scripts import browser_util as bu

    class Loc:
        def __init__(self, text):
            self.text = text

        def inner_text(self, timeout=0):
            return self.text

        def all(self):
            return []

    class Page:
        def __init__(self, text):
            self.text = text

        def content(self):
            return "<img src='data:image/png;base64," + "A" * 300 + "'>"

        def locator(self, sel):
            return Loc(self.text if sel == "body" else "")

    assert bu.secret_on_page(Page("ความลับแชนแนล " + "a1" * 16))
    assert not bu.secret_on_page(Page("ความลับแชนแนล ••••••••(hidden)"))      # masked page, long base64 only in HTML
