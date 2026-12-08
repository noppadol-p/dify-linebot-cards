"""
Tests for scripts/fetch_debug_key.py (no browser opened): console API prefix detection, response validation,
other lines kept when writing .env, and .env created from .env.example.
"""
import pytest

from scripts import fetch_debug_key as fk

KEY = "1a2b3c4d-5e6f-7a8b-9c0d-112233445566"


@pytest.mark.parametrize("url,prefix", [
    ("https://cloud.dify.ai/console/api/account/profile", "https://cloud.dify.ai/console/api"),
    ("https://dify.example.com/console/api/workspaces/current", "https://dify.example.com/console/api"),
    ("http://localhost:5001/console/api", "http://localhost:5001/console/api"),
    ("https://dify.example.com/sub/console/api/apps?page=1", "https://dify.example.com/sub/console/api"),
    ("https://cloud.dify.ai/api/messages", None),
    ("https://cloud.dify.ai/plugins", None),
])
def test_console_prefix(url, prefix):
    assert fk.console_prefix(url) == prefix


def test_parse_debug_info_ok():
    v = fk.parse_debug_info({"key": KEY, "host": "debug.dify.ai", "port": 5003})
    assert v == {"INSTALL_METHOD": "remote", "REMOTE_INSTALL_HOST": "debug.dify.ai",
                 "REMOTE_INSTALL_PORT": "5003", "REMOTE_INSTALL_KEY": KEY}


@pytest.mark.parametrize("data", [None, [], {"key": KEY, "host": "h"}, {"key": "", "host": "h", "port": 1}])
def test_parse_debug_info_rejects_bad_response(data):
    with pytest.raises(ValueError):
        fk.parse_debug_info(data)


def test_update_env_replaces_values_and_keeps_other_lines(tmp_path):
    env = tmp_path / ".env"
    env.write_text("# comment\nINSTALL_METHOD=remote\nREMOTE_INSTALL_HOST=old\nREMOTE_INSTALL_KEY=****\n"
                   "GEVENT_RESOLVER=block\n", encoding="utf-8")
    fk.update_env(env, {"REMOTE_INSTALL_HOST": "debug.dify.ai", "REMOTE_INSTALL_PORT": "5003",
                        "REMOTE_INSTALL_KEY": KEY})
    lines = env.read_text(encoding="utf-8").splitlines()
    assert lines == ["# comment", "INSTALL_METHOD=remote", "REMOTE_INSTALL_HOST=debug.dify.ai",
                     f"REMOTE_INSTALL_KEY={KEY}", "GEVENT_RESOLVER=block", "REMOTE_INSTALL_PORT=5003"]


def test_update_env_creates_from_example(tmp_path):
    example = tmp_path / ".env.example"
    example.write_text("INSTALL_METHOD=remote\nREMOTE_INSTALL_KEY=****\n", encoding="utf-8")
    fk.update_env(tmp_path / ".env", {"REMOTE_INSTALL_KEY": KEY}, example)
    assert (tmp_path / ".env").read_text(encoding="utf-8") == f"INSTALL_METHOD=remote\nREMOTE_INSTALL_KEY={KEY}\n"
