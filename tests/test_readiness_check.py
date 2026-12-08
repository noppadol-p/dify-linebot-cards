"""
Tests for scripts/readiness_check.py: .env creation and checks, placeholder key, GEVENT_RESOLVER on Windows,
Python version, network check, and the key never appearing in the output.
"""
import json
import socket

from scripts import readiness_check as rc

EXAMPLE = ("INSTALL_METHOD=remote\nREMOTE_INSTALL_HOST=debug.dify.ai\n"
           "REMOTE_INSTALL_PORT=5003\nREMOTE_INSTALL_KEY=********-****-****-****-************\n")
REAL_KEY = "1a2b3c4d-5e6f-7a8b-9c0d-112233445566"


def _env(tmp_path, text):
    (tmp_path / ".env").write_text(text, encoding="utf-8")


def test_python_version():
    assert rc.check_python((3, 12, 1)).status == rc.PASS
    assert rc.check_python((3, 11, 9)).status == rc.FAIL


def test_env_file_missing_then_fixed(tmp_path):
    (tmp_path / ".env.example").write_text(EXAMPLE, encoding="utf-8")
    assert rc.check_env_file(tmp_path).status == rc.FAIL
    assert rc.check_env_file(tmp_path, fix=True).status == rc.PASS
    assert (tmp_path / ".env").read_text(encoding="utf-8") == EXAMPLE


def test_placeholder_key_fails(tmp_path):
    _env(tmp_path, EXAMPLE)
    c = rc.check_env_values(tmp_path)
    assert c.status == rc.FAIL and "placeholder" in c.detail


def test_missing_values_fail(tmp_path):
    _env(tmp_path, "INSTALL_METHOD=remote\n")
    c = rc.check_env_values(tmp_path)
    assert c.status == rc.FAIL and "REMOTE_INSTALL_KEY" in c.detail


def test_real_key_passes_and_is_never_printed(tmp_path):
    _env(tmp_path, EXAMPLE.replace("********-****-****-****-************", REAL_KEY))
    c = rc.check_env_values(tmp_path)
    assert c.status == rc.PASS
    assert REAL_KEY not in json.dumps(c.__dict__)


def test_windows_gevent_fix_appends_line(tmp_path, monkeypatch):
    monkeypatch.delenv("GEVENT_RESOLVER", raising=False)
    _env(tmp_path, EXAMPLE.rstrip("\n"))
    assert rc.check_windows_gevent(tmp_path, platform="win32").status == rc.FAIL
    assert rc.check_windows_gevent(tmp_path, fix=True, platform="win32").status == rc.PASS
    assert rc.read_env(tmp_path / ".setup.env")["GEVENT_RESOLVER"] == "block"   # made by the script, not in .env
    assert rc.check_windows_gevent(tmp_path, platform="win32").status == rc.PASS


def test_main_py_sets_gevent_resolver(tmp_path, monkeypatch):
    monkeypatch.delenv("GEVENT_RESOLVER", raising=False)
    (tmp_path / "main.py").write_text((rc.Path(__file__).resolve().parent.parent / "main.py").read_text(encoding="utf-8"),
                                      encoding="utf-8")
    assert rc.check_windows_gevent(tmp_path, platform="win32").status == rc.PASS


def test_debug_values_come_from_setup_env(tmp_path):
    (tmp_path / ".setup.env").write_text("INSTALL_METHOD=remote\nREMOTE_INSTALL_HOST=h\nREMOTE_INSTALL_PORT=5003\n"
                                         "REMOTE_INSTALL_KEY=abc\n", encoding="utf-8")
    (tmp_path / ".env").write_text("LINE_DISPLAY_NAME=x\nREMOTE_INSTALL_KEY=\n", encoding="utf-8")
    assert rc.check_env_values(tmp_path).status == rc.PASS


def test_windows_gevent_skipped_elsewhere(tmp_path):
    assert rc.check_windows_gevent(tmp_path, platform="linux").status == rc.SKIP


def test_dify_reachable_uses_env_host(tmp_path, monkeypatch):
    _env(tmp_path, EXAMPLE)
    calls = []

    class Conn:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake_connect(addr, timeout):
        calls.append(addr)
        return Conn()

    monkeypatch.setattr(socket, "create_connection", fake_connect)
    assert rc.check_dify_reachable(tmp_path).status == rc.PASS
    assert calls == [("debug.dify.ai", 5003)]


def test_dify_unreachable_fails(tmp_path, monkeypatch):
    _env(tmp_path, EXAMPLE)

    def boom(addr, timeout):
        raise OSError("down")

    monkeypatch.setattr(socket, "create_connection", boom)
    assert rc.check_dify_reachable(tmp_path).status == rc.FAIL


def test_run_checks_offline_without_tests(tmp_path):
    (tmp_path / ".env.example").write_text(EXAMPLE, encoding="utf-8")
    checks = {c.name: c.status for c in rc.run_checks(tmp_path, fix=True, run_tests=False, online=False)}
    assert checks["env_file"] == rc.PASS
    assert checks["env_values"] == rc.FAIL      # placeholder key until the user pastes the real one
    assert checks["tests"] == rc.SKIP and checks["dify_reachable"] == rc.SKIP
