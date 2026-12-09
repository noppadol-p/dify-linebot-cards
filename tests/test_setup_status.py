"""
Tests for scripts/setup_status.py: tells apart running, planned wait, stalled, process ended, failed, and known causes.
"""
from scripts import setup_status as ss

NOW = 10_000.0


def st(**kw):
    base = {"state": "running", "task": "dify-knowledge", "index": 5, "total": 8, "title": "Knowledge",
            "pid": 1, "last_output": NOW - 5, "last_line": "uploaded 17 files", "recent": []}
    base.update(kw)
    return base


alive = lambda pid: True      # noqa: E731
dead = lambda pid: False      # noqa: E731


def test_running_with_progress_and_eta():
    recent = [[NOW - 60, "indexing file 1/17: 0/1 done, chunks 100/277"],
              [NOW - 10, "indexing file 1/17: 0/1 done, chunks 150/277"]]
    info = ss.diagnose(st(recent=recent, last_line=recent[-1][1], last_output=NOW - 10), NOW, alive)
    assert info["state"] == "running" and info["progress"] == "150/277" and 100 < info["eta_s"] < 200


def test_planned_wait_is_not_a_stall():
    line = "Dify rate limit of this plan: waiting 60 s, then trying again"
    info = ss.diagnose(st(last_line=line, recent=[[NOW - 70, line]], last_output=NOW - 70), NOW, alive)
    assert info["state"] == "waiting" and "60" in info["say"]


def test_stall_and_dead_process():
    assert ss.diagnose(st(last_output=NOW - 400), NOW, alive)["state"] == "stalled"
    info = ss.diagnose(st(), NOW, dead)
    assert info["state"] == "dead" and "--from dify-knowledge" in info["next"]


def test_failed_shows_known_cause_and_next_command():
    line = "FAIL: indexing failed: Vector storage is estimated to reach 70 MB after this upload, exceeding the 50 MB limit of the current plan."
    info = ss.diagnose(st(state="failed", last_line=line, recent=[[NOW, line]],
                          next_command="python scripts/auto_setup.py --from dify-knowledge"), NOW, alive)
    assert info["state"] == "failed" and "vector" in info["cause"] and "--from dify-knowledge" in info["next"]
    assert "สาเหตุที่รู้จัก" in ss.render(info)


def test_user_action_and_no_run():
    info = ss.diagnose(st(last_line="  google: waiting for the user to sign in"), NOW, alive)
    assert info["state"] == "waiting" and "Google" in info["user_action"]
    assert ss.diagnose({}, NOW, alive)["state"] == "none"


def test_auto_setup_writes_status(tmp_path, monkeypatch):
    from scripts import auto_setup as au
    status = tmp_path / "s.json"
    monkeypatch.setattr(au, "STATUS", status)
    monkeypatch.setattr(au, "SHOTS", tmp_path / "shots")
    au.run(["--only", "crawl"], runner=lambda cmd, cwd: 0, progress=tmp_path / "p.json")
    data = ss.load(status)
    assert data["state"] == "done" and "crawl" in data["done"]


def test_continue_command_uses_the_venv_python(tmp_path):
    # The "ทำต่อด้วย" command must use the project's .venv python, not the system python
    from scripts import auto_setup as au
    exe = tmp_path / ".venv" / "Scripts" / "python.exe"
    exe.parent.mkdir(parents=True)
    exe.write_text("", encoding="utf-8")
    assert au.python_cmd(str(exe), tmp_path).replace("\\", "/") == ".venv/Scripts/python"
    assert au.python_cmd(str(tmp_path.parent / "python.exe"), tmp_path) == "python"
    info = ss.diagnose(st(python=r".venv\Scripts\python"), NOW, dead)
    assert info["next"] == r".venv\Scripts\python scripts/auto_setup.py --from dify-knowledge"


def test_messaging_api_step_prints_progress():
    # Enabling Messaging API takes several minutes: every step must print output, or auto_setup wrongly reports STALLED
    import inspect
    from scripts import line_setup as ls
    src = inspect.getsource(ls.enable_messaging_api)
    assert src.count("say(") >= 3


def test_class_mode_ends_with_a_stop_for_the_learners(tmp_path, monkeypatch, capsys):
    from scripts import auto_setup as au
    import dify_setup
    status = tmp_path / "s.json"
    monkeypatch.setattr(au, "STATUS", status)
    monkeypatch.setattr(au, "SHOTS", tmp_path / "shots")
    monkeypatch.setattr(dify_setup, "class_mode", lambda env_file=None: True)
    au.run(["--only", "crawl"], runner=lambda cmd, cwd: 0, progress=tmp_path / "p.json")
    assert "STOP FOR USER: class exercise" in capsys.readouterr().out
    info = ss.diagnose(ss.load(status), NOW, alive)
    assert info["state"] == "done" and "class_check.py" in info["user_action"]
    assert "faq.md" in ss.render(info)
