"""
Tests for scripts/line_setup.py (no browser opened): Channel ID / secret / token taken from the page text,
LINE settings in .env and their defaults, and only an OA with exactly the same name is accepted.
"""
from scripts import line_setup as ls

SECRET = "0123456789abcdef0123456789abcdef"
TOKEN = "A" * 120 + "/+=" + "b" * 60


def test_reads_values_from_page_text():
    text = f"สถานะ\nกำลังใช้งาน\nแชนแนล ID\n2013060445\nคัดลอก\nความลับแชนแนล\n{SECRET}\nคัดลอก"
    assert ls.find_channel_id(text) == "2013060445"
    assert ls.find_secret(text) == SECRET
    assert ls.find_channel_id("Channel ID 2012025226") == "2012025226"
    assert ls.find_token(f"Channel access token (long-lived)\n{TOKEN}\nReissue") == TOKEN
    assert ls.find_token("short text") == "" and ls.find_secret("no secret") == ""


def test_settings_defaults_and_channel_name(tmp_path):
    env = tmp_path / ".env"
    env.write_text("LINE_DISPLAY_NAME=Jong Stit (V1)\nLINE_OA_EMAIL=\n", encoding="utf-8")
    cfg = ls.settings(env)
    assert cfg["name"] == "Jong Stit (V1)" and cfg["email"] == ""
    assert (cfg["company"], cfg["group"], cfg["category"]) == ("Jong Stit", "74", "696")
    env.write_text("LINE_DISPLAY_NAME=Shop\nLINE_CHANNEL_NAME=Other OA\n", encoding="utf-8")
    assert ls.settings(env)["name"] == "Other OA"


def test_switch_labels():
    assert ls.GREETING.search("ข้อความทักทายเพื่อนใหม่ ส่งข้อความอัตโนมัติ...")
    assert ls.AUTO_REPLY.search("ข้อความตอบกลับอัตโนมัติ ส่งข้อความตอบอัตโนมัติ...")
    # A description in the "แชท" row that mentions other features must not be misread either
    assert not ls.AUTO_REPLY.search("ข้อความทักทายเพื่อนใหม่ เปิดหน้าจอตั้งค่าข้อความตอบกลับอัตโนมัติ")
    assert ls.WEBHOOK.search("Webhook โปรดตั้งค่า URL Webhook")


def test_send_buttons_of_the_oa_form():
    assert ls.SEND_BUTTON.match("ตกลง") and ls.SEND_BUTTON.match("เสร็จสิ้น")
    assert not ls.SEND_BUTTON.match("ยกเลิก")


def test_goto_survives_a_redirect_abort():
    """manager.line.biz may redirect while loading (net::ERR_ABORTED); goto waits for the new page."""
    from scripts import line_setup as ls

    class P:
        url = "about:blank"
        calls = 0
        def goto(self, url, wait_until=None):
            P.calls += 1
            self.url = "https://manager.line.biz/account/@x"
            raise RuntimeError("Page.goto: net::ERR_ABORTED at " + url)
        def wait_for_load_state(self, *a, **k):
            pass
        def wait_for_timeout(self, ms):
            pass

    p = P()
    ls.goto(p, ls.MANAGER)
    assert P.calls == 1 and p.url.startswith("https://manager.line.biz/")


def test_goto_raises_other_errors():
    import pytest
    from scripts import line_setup as ls

    class P:
        url = "about:blank"
        def goto(self, url, wait_until=None):
            raise RuntimeError("net::ERR_NAME_NOT_RESOLVED")

    with pytest.raises(RuntimeError):
        ls.goto(P(), ls.MANAGER)
