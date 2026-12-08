"""
Tests for scripts/openrouter_key.py (offline): finding the key in the page text, a valid key is not recreated,
and the output never contains the key.
"""
from scripts import openrouter_key as ok

KEY = "sk-or-v1-" + "a1" * 32


def test_find_key():
    assert ok.find_key(f"<div>Your key: <code>{KEY}</code></div>") == KEY
    assert ok.find_key("no key here sk-or-v1-short") is None


def test_working_key_is_kept(tmp_path, monkeypatch, capsys):
    env = tmp_path / ".setup.env"
    env.write_text(f"OPENROUTER_API_KEY={KEY}\n", encoding="utf-8")
    monkeypatch.setattr(ok, "SETUP_ENV", env)
    monkeypatch.setattr(ok, "ENV_FILE", tmp_path / "none.env")
    monkeypatch.setattr(ok, "key_status", lambda k: "ok")
    monkeypatch.setattr(ok, "create_key_in_browser", lambda: (_ for _ in ()).throw(AssertionError("no browser")))
    assert ok.main([]) == 0
    assert KEY not in capsys.readouterr().out


def test_missing_key_is_created_and_saved(tmp_path, monkeypatch, capsys):
    env = tmp_path / ".setup.env"
    env.write_text("LINE_CHANNEL_SECRET=x\n", encoding="utf-8")
    monkeypatch.setattr(ok, "SETUP_ENV", env)
    monkeypatch.setattr(ok, "ENV_FILE", tmp_path / "none.env")
    monkeypatch.setattr(ok, "key_status", lambda k: "ok" if k == KEY else "invalid")
    monkeypatch.setattr(ok, "create_key_in_browser", lambda: KEY)
    assert ok.main([]) == 0
    assert f"OPENROUTER_API_KEY={KEY}" in env.read_text(encoding="utf-8")
    assert "LINE_CHANNEL_SECRET=x" in env.read_text(encoding="utf-8")
    assert KEY not in capsys.readouterr().out


class FakeLoc:
    def __init__(self, n):
        self.n, self.clicked = n, False

    def count(self):
        return self.n

    def nth(self, i):
        return self

    @property
    def first(self):
        return self

    def is_visible(self):
        return True

    def click(self, timeout=None):
        self.clicked = True


class FakePage:
    def __init__(self, url, chooser=0, consent=0, google=0, signin=0):
        self.url = url
        self.locs = {"[data-identifier]": FakeLoc(chooser),
                     'button[aria-label*="Google" i]:visible': FakeLoc(google)}
        self.roles = {"consent": FakeLoc(consent), "google": FakeLoc(google), "signin": FakeLoc(signin)}

    def locator(self, sel, **kw):
        return self.locs.get(sel, FakeLoc(0))

    def get_by_role(self, role, name):
        if name is ok.CONSENT:
            return self.roles["consent"]
        if name is ok.GOOGLE:
            return self.roles["google"] if role == "button" else FakeLoc(0)
        return self.roles["signin"] if role == "button" else FakeLoc(0)


def test_auto_sign_in_picks_first_google_account():
    page = FakePage("https://accounts.google.com/o/oauth2/v2/auth?x", chooser=2)
    assert ok.auto_sign_in_step(page) == "google: picked the first account"
    assert page.locs["[data-identifier]"].clicked


def test_auto_sign_in_goes_google_then_waits_for_user_without_accounts():
    assert ok.auto_sign_in_step(FakePage("https://openrouter.ai/", google=1)) == "openrouter: continue with Google"
    assert ok.auto_sign_in_step(FakePage("https://openrouter.ai/", signin=1)) == "openrouter: opened sign in"
    assert ok.auto_sign_in_step(FakePage("https://accounts.google.com/signin")) == "google: waiting for the user to sign in"


def test_no_second_sign_in_click_on_the_sign_in_page():
    page = FakePage("https://openrouter.ai/sign-in?redirect_url=x", signin=1)
    assert ok.auto_sign_in_step(page) == ""
    assert not page.roles["signin"].clicked


def test_google_icon_button_by_aria_label():
    page = FakePage("https://openrouter.ai/sign-in?redirect_url=x", google=2)
    assert ok.auto_sign_in_step(page) == "openrouter: continue with Google"
    assert page.locs['button[aria-label*="Google" i]:visible'].clicked


def test_keys_page_and_new_key_button():
    # 2026-12: the keys page moved to /workspace-redirect/keys and the button is called "New key"
    assert ok.on_keys_page("https://openrouter.ai/workspace-redirect/keys")
    assert ok.on_keys_page("https://openrouter.ai/settings/keys")
    assert not ok.on_keys_page("https://openrouter.ai/keys-docs") and not ok.on_keys_page("https://openrouter.ai/")
    assert ok.CREATE_BUTTON.search("New key") and ok.CREATE_BUTTON.search("Create API key")
    assert not ok.IN_AUTH_FLOW.search("https://openrouter.ai/workspace-redirect/keys")


def test_own_key_in_env_is_used_first(tmp_path, monkeypatch, capsys):
    env = tmp_path / ".env"
    env.write_text(f"OPENROUTER_API_KEY={KEY}\n", encoding="utf-8")
    monkeypatch.setattr(ok, "ENV_FILE", env)
    monkeypatch.setattr(ok, "SETUP_ENV", tmp_path / ".setup.env")
    monkeypatch.setattr(ok, "key_status", lambda k: "ok")
    monkeypatch.setattr(ok, "create_key_in_browser", lambda: (_ for _ in ()).throw(AssertionError("no browser")))
    assert ok.main([]) == 0
    out = capsys.readouterr().out
    assert "from .env" in out and KEY not in out
