"""
Tests for scripts/env_check.py: copies .env.example when .env is missing; prints MISSING when OPENROUTER_API_KEY is empty (never prints the key).
"""
from scripts import env_check as ec


def test_creates_env_from_example_and_reports_missing_key(tmp_path, capsys):
    (tmp_path / ".env.example").write_text("LINE_DISPLAY_NAME=Shop\nOPENROUTER_API_KEY=\n", encoding="utf-8")
    assert ec.check(tmp_path) == 1
    out = capsys.readouterr().out
    assert "CREATED" in out and "MISSING: OPENROUTER_API_KEY" in out
    assert (tmp_path / ".env").read_text(encoding="utf-8") == (tmp_path / ".env.example").read_text(encoding="utf-8")


def test_key_set_is_not_printed(tmp_path, capsys):
    (tmp_path / ".env").write_text("OPENROUTER_API_KEY=sk-or-v1-secret\n", encoding="utf-8")
    assert ec.check(tmp_path) == 0
    out = capsys.readouterr().out
    assert "OK: OPENROUTER_API_KEY is set" in out and "secret" not in out


def test_start_prompt_checks_env_first():
    text = (ec.ROOT / "START.MD").read_text(encoding="utf-8")
    assert text.index("scripts/env_check.py") < text.index("scripts/open_logins.py")
    assert "```diff" in text and "````text" in text      # red warning box inside the prompt box
    assert "หยุดรอ" in text and "ยังไม่ต้องเปิด browser" in text   # no key: wait, open no browser yet


def test_key_window_result_is_written_to_env_only(tmp_path, monkeypatch, capsys):
    env = tmp_path / ".env"
    env.write_text("# my settings\nLINE_DISPLAY_NAME=Shop\nOPENROUTER_API_KEY=\nOTHER=1\n", encoding="utf-8")

    def fake_window(path):
        ec.set_env_value(path, "OPENROUTER_API_KEY", "sk-or-v1-" + "a" * 64)
        return True

    monkeypatch.setattr(ec, "ask_key", fake_window)
    assert ec.check(tmp_path, ask=True) == 0
    lines = env.read_text(encoding="utf-8").splitlines()
    assert lines == ["# my settings", "LINE_DISPLAY_NAME=Shop", "OPENROUTER_API_KEY=sk-or-v1-" + "a" * 64, "OTHER=1"]
    assert "sk-or-v1-a" not in capsys.readouterr().out          # never printed


def test_key_format_is_checked_before_asking_openrouter():
    assert "sk-or-v1-" in ec.key_problem("abc")


def test_no_key_means_red_warning_and_wait_for_the_word_continue():
    # No key: red warning, stop and wait, tell the user to type "ทำต่อ" once it is filled in; the key never goes through the chat
    text = (ec.ROOT / "START.MD").read_text(encoding="utf-8")
    assert 'ให้พิมพ์คำว่า "ทำต่อ"' in text and "หยุดรอ" in text and "--stdin" not in text
    assert not hasattr(ec, "save_from_stdin")
