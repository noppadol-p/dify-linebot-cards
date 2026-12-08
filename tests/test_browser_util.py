"""
scripts/browser_util.py 的測試（不開瀏覽器）：關閉瀏覽器前儲存 cookie（包含 session cookie），
下次開啟時放回，過期的略過；瀏覽器已被使用者關閉時保留上次的檔案。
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
    bu.close_chrome(FakeCtx(closed=True), tmp_path)       # 不拋例外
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
    assert g.allow("google") and not g.allow("google")          # 45 秒內不重按
    now[0] += 46
    assert g.allow("google")
    now[0] += 46
    assert g.allow("google")
    now[0] += 46
    assert not g.allow("google")                                # 每次執行最多 3 次
    assert g.allow("other")
    g.wait(say=lambda m: None)
    g.wait(say=lambda m: None)
    assert slept == [60, 120]                                   # 429 時等待時間加倍
