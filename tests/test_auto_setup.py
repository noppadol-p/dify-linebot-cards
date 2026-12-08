"""
scripts/auto_setup.py 的測試：步驟依序執行、前一步成功就直接進下一步、失敗就停下，
--resume 會傳給各步驟。
"""
from scripts import auto_setup as au


def test_runs_all_steps_in_order():
    seen = []
    assert au.run([], runner=lambda cmd, cwd: seen.append(cmd[1].rsplit("\\", 1)[-1].rsplit("/", 1)[-1]) or 0) == 0
    assert seen == ["crawl_jongstit.py", "openrouter_key.py", "dify_setup.py"]


def test_stops_at_first_failure(capsys):
    seen = []

    def runner(cmd, cwd):
        seen.append(cmd)
        return 1 if "openrouter_key.py" in cmd[1] else 0

    assert au.run([], runner=runner) == 1
    assert len(seen) == 2 and "STOPPED at step 2/3" in capsys.readouterr().out


def test_resume_is_passed_on():
    seen = []
    au.run(["--resume"], runner=lambda cmd, cwd: seen.append(cmd) or 0)
    assert "--offline" in seen[0] and "--resume" in seen[2]
