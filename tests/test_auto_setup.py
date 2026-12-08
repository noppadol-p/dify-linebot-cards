"""
Tests for scripts/auto_setup.py: tasks run in order; on failure it stops and says which task to continue from;
--continue / --from / --only run only unfinished or chosen tasks; --resume is passed on to each step.
"""
from scripts import auto_setup as au


def names(seen):
    return [(c[1].replace("\\", "/").rsplit("/", 1)[-1], c[3] if len(c) > 3 and c[2] == "--only" else "") for c in seen]


def test_runs_all_tasks_in_order(tmp_path):
    seen = []
    prog = tmp_path / "p.json"
    assert au.run([], runner=lambda cmd, cwd: seen.append(cmd) or 0, progress=prog) == 0
    assert [n for n in names(seen)] == [("crawl_jongstit.py", ""), ("openrouter_key.py", ""),
                                        ("knowledge_check.py", ""), ("line_setup.py", ""),
                                        ("dify_setup.py", "reset"), ("dify_setup.py", "models"),
                                        ("dify_setup.py", "knowledge"), ("dify_setup.py", "app"),
                                        ("dify_setup.py", "plugin"), ("dify_setup.py", "endpoint"),
                                        ("line_setup.py", "")]
    assert au.load_done(prog) == au.IDS


def test_stops_and_says_how_to_continue(tmp_path, capsys):
    seen = []
    prog = tmp_path / "p.json"

    def runner(cmd, cwd):
        seen.append(cmd)
        return 1 if "knowledge" in cmd else 0

    assert au.run([], runner=runner, progress=prog) == 1
    out = capsys.readouterr().out
    assert "STOPPED at task 7/11 dify-knowledge" in out and "--from dify-knowledge" in out
    assert au.load_done(prog) == ["crawl", "openrouter", "knowledge-check", "line", "dify-reset", "dify-models"]

    # Continue from the failed task: tasks finished before it do not run again
    seen.clear()
    assert au.run(["--continue"], runner=lambda cmd, cwd: seen.append(cmd) or 0, progress=prog) == 0
    assert [n[1] for n in names(seen)] == ["knowledge", "app", "plugin", "endpoint", ""]


def test_from_and_only(tmp_path):
    prog = tmp_path / "p.json"
    au.save_done(au.IDS, prog)
    seen = []
    au.run(["--only", "dify-app"], runner=lambda cmd, cwd: seen.append(cmd) or 0, progress=prog)
    assert [n[1] for n in names(seen)] == ["app"]
    seen.clear()
    au.run(["--from", "dify-plugin"], runner=lambda cmd, cwd: seen.append(cmd) or 0, progress=prog)
    assert [n[1] for n in names(seen)] == ["plugin", "endpoint", ""]


def test_new_run_resets_progress(tmp_path):
    prog = tmp_path / "p.json"
    au.save_done(au.IDS, prog)
    seen = []
    au.run([], runner=lambda cmd, cwd: seen.append(cmd) or 0, progress=prog)
    assert len(seen) == len(au.IDS)


def test_resume_is_passed_on(tmp_path):
    seen = []
    au.run(["--resume"], runner=lambda cmd, cwd: seen.append(cmd) or 0, progress=tmp_path / "p.json")
    assert "--offline" in seen[0] and all("--resume" in c for c in seen if "dify_setup.py" in c[1])


def test_watchdog_reports_a_stalled_task():
    import sys
    lines = []
    code = au.watched_call([sys.executable, "-c", "import time; print('step a', flush=True); time.sleep(2.5)"],
                           cwd=".", stall=1, say=lambda m, flush=True: lines.append(m))
    assert code == 0 and lines[0] == "step a"
    assert any(l.startswith("STALLED:") and "step a" in l for l in lines)


def test_progress_file_is_ignored():
    from pathlib import Path
    root = Path(au.ROOT)
    assert ".setup.progress.json" in (root / ".gitignore").read_text(encoding="utf-8")
    assert ".setup.progress.json" in (root / ".difyignore").read_text(encoding="utf-8")
