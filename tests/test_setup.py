"""
Tests for SetupEndpoint: GET shows the form and derives the Webhook URL, a wrong Secret leaves LINE untouched,
on success the Webhook is set and tested, a hint when Use webhook is off, non-https URLs are rejected.
Also tests the new LineClient webhook API (patching requests; nothing really connects to LINE).
"""
from unittest.mock import MagicMock, patch

import pytest
from werkzeug.test import EnvironBuilder
from werkzeug.wrappers import Request

from core.line_client import LineClient
from endpoints.setup import SetupEndpoint, derive_webhook_url

SECRET = "sec"
TOKEN = "tok"
SETTINGS = {"channel_secret": SECRET, "channel_access_token": TOKEN}
URL = "https://abc123.ai-plugin.io/"


def _get(headers=None) -> Request:
    return Request(EnvironBuilder(method="GET", path="/setup", headers=headers or {}).get_environ())


def _post(secret=SECRET, url=URL) -> Request:
    return Request(EnvironBuilder(method="POST", path="/setup",
                                  data={"channel_secret": secret, "webhook_url": url}).get_environ())


@pytest.fixture
def env():
    line = MagicMock()
    line.set_webhook.return_value = (True, "")
    line.get_webhook_info.return_value = {"endpoint": URL, "active": True}
    line.test_webhook.return_value = {"success": True}
    ep = SetupEndpoint.__new__(SetupEndpoint)
    with patch("endpoints.setup.LineClient", return_value=line):
        yield ep, line


# ── Derive the Webhook URL ────────────────────────────────

def test_derive_url_strips_setup_path_from_hook_url():
    req = _get({"Dify-Hook-Url": "https://dify.example.com/e/hook1/setup"})
    assert derive_webhook_url(req) == "https://dify.example.com/e/hook1/"


def test_derive_url_keeps_root_hook_url():
    assert derive_webhook_url(_get({"Dify-Hook-Url": URL})) == URL


def test_derive_url_falls_back_to_host_header():
    assert derive_webhook_url(_get({"Host": "abc123.ai-plugin.io"})) == URL


# ── Endpoint ──────────────────────────────────────────

def test_get_shows_form_with_derived_url(env):
    ep, line = env
    resp = ep._invoke(_get({"Dify-Hook-Url": URL + "setup"}), {}, SETTINGS)
    page = resp.get_data(as_text=True)
    assert resp.status_code == 200 and "<form" in page and URL in page
    line.set_webhook.assert_not_called()


def test_missing_settings_returns_400(env):
    ep, _ = env
    assert ep._invoke(_get(), {}, {}).status_code == 400


def test_wrong_secret_does_not_touch_line(env):
    ep, line = env
    resp = ep._invoke(_post(secret="wrong"), {}, SETTINGS)
    assert resp.status_code == 403
    line.set_webhook.assert_not_called()


def test_non_https_url_rejected(env):
    ep, line = env
    resp = ep._invoke(_post(url="http://evil.example/"), {}, SETTINGS)
    assert resp.status_code == 400
    line.set_webhook.assert_not_called()


def test_success_sets_and_tests_webhook(env):
    ep, line = env
    resp = ep._invoke(_post(), {}, SETTINGS)
    page = resp.get_data(as_text=True)
    assert resp.status_code == 200
    line.set_webhook.assert_called_once_with(URL)
    line.test_webhook.assert_called_once_with(URL)
    assert "reached the plugin" in page and "is on" in page


def test_warns_when_use_webhook_is_off(env):
    ep, line = env
    line.get_webhook_info.return_value = {"endpoint": URL, "active": False}
    page = ep._invoke(_post(), {}, SETTINGS).get_data(as_text=True)
    assert "is off" in page


def test_line_rejects_url(env):
    ep, line = env
    line.set_webhook.return_value = (False, "LINE API 400: invalid")
    resp = ep._invoke(_post(), {}, SETTINGS)
    assert resp.status_code == 502
    line.test_webhook.assert_not_called()


# ── LineClient webhook API ─────────────────────────

def _resp(status=200, json_data=None, text=""):
    r = MagicMock(status_code=status, text=text)
    r.json.return_value = json_data if json_data is not None else {}
    return r


def test_client_set_webhook_puts_endpoint():
    with patch("core.line_client.requests.put", return_value=_resp()) as put:
        assert LineClient(TOKEN).set_webhook(URL) == (True, "")
    assert put.call_args.args[0].endswith("/bot/channel/webhook/endpoint")
    assert put.call_args.kwargs["json"] == {"endpoint": URL}


def test_client_set_webhook_reports_error():
    with patch("core.line_client.requests.put", return_value=_resp(400, text="bad url")):
        ok, err = LineClient(TOKEN).set_webhook(URL)
    assert ok is False and "400" in err


def test_client_test_webhook_returns_result():
    with patch("core.line_client.requests.post", return_value=_resp(json_data={"success": True})) as post:
        assert LineClient(TOKEN).test_webhook(URL) == {"success": True}
    assert post.call_args.args[0].endswith("/bot/channel/webhook/test")
