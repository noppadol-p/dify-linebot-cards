"""
Tests for scripts/open_logins.py: tab 1 is LINE, tab 2 is Dify; sign-in is judged from the URL only, with no clicking or typing.
"""
from scripts import open_logins as ol


def test_line_sign_in_is_read_from_the_url():
    assert ol.line_signed_in("https://manager.line.biz/")
    assert ol.line_signed_in("https://manager.line.biz/account/@abc/setting")
    assert not ol.line_signed_in("https://account.line.biz/login?redirectUri=https%3A%2F%2Fmanager.line.biz%2F")
    assert not ol.line_signed_in("about:blank")


def test_dify_sign_in_is_read_from_the_url():
    assert ol.dify_signed_in("https://cloud.dify.ai/apps")
    assert not ol.dify_signed_in("https://cloud.dify.ai/signin")
    assert not ol.dify_signed_in("https://accounts.google.com/o/oauth2/auth")
    assert ol.dify_signed_in("https://dify.example.com/apps", "https://dify.example.com")


def test_start_prompt_uses_the_script():
    text = (ol.Path(__file__).resolve().parent.parent / "START.MD").read_text(encoding="utf-8")
    assert "scripts/open_logins.py" in text and "docs/prompts/start.md" in text


def test_start_prompt_names_the_systems_not_signed_in_in_red():
    text = (ol.Path(__file__).resolve().parent.parent / "START.MD").read_text(encoding="utf-8")
    assert "open_logins.py --no-wait" in text and "WAITING: not signed in" in text
    assert "กรุณา login ระบบเหล่านี้ให้ครบก่อน" in text and text.count('"ทำต่อ"') >= 2


def test_start_prompt_goes_on_to_the_master_prompt_only_after_done():
    text = (ol.Path(__file__).resolve().parent.parent / "START.MD").read_text(encoding="utf-8")
    step5 = text[text.index("5. เมื่อขึ้น DONE"):]
    assert "docs/prompts/setup.md" in step5 and "auto_setup.py" in step5 and "ห้ามเริ่มขั้นนี้ถ้ายังไม่ขึ้น DONE" in step5


def test_start_prompt_never_starts_a_second_setup_at_the_same_time():
    text = (ol.Path(__file__).resolve().parent.parent / "START.MD").read_text(encoding="utf-8")
    step5 = text[text.index("5. เมื่อขึ้น DONE"):]
    assert step5.index("scripts/setup_status.py") < step5.index("docs/prompts/setup.md")
    assert "ห้ามเริ่มรอบใหม่ซ้อน" in step5 and "WAITING FOR USER" in step5


def test_console_sign_in_is_read_from_the_url():
    """Tab 3: the LINE Developers Console keeps its own sign-in (the line task reads the token there)."""
    assert ol.console_signed_in("https://developers.line.biz/console/")
    assert ol.console_signed_in("https://developers.line.biz/console/channel/123/messaging-api")
    assert not ol.console_signed_in("https://account.line.biz/login?redirectUri=https%3A%2F%2Fdevelopers.line.biz%2Fconsole%2F")
    assert not ol.console_signed_in("https://manager.line.biz/")


def test_the_two_line_tabs_are_told_apart():
    """Both LINE sites send a signed-out visitor to the same login host; the redirect says whose tab it is."""
    assert ol.line_tab_kind("https://manager.line.biz/account/@x") == "oa"
    assert ol.line_tab_kind("https://developers.line.biz/console/") == "console"
    assert ol.line_tab_kind("https://account.line.biz/login?redirectUri=https%3A%2F%2Fdevelopers.line.biz%2Fconsole%2F") == "console"
    assert ol.line_tab_kind("https://account.line.biz/login?redirectUri=https%3A%2F%2Fmanager.line.biz%2F") == "oa"
    assert ol.line_tab_kind("https://cloud.dify.ai/apps") == ""
