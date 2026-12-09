"""
Run the whole setup as a list of tasks; the user only watches (and types the Google
password once if this Chrome profile was never signed in).

    python scripts/auto_setup.py                    # reset and build everything (default)
    python scripts/auto_setup.py --continue         # continue from the first task not done yet
    python scripts/auto_setup.py --from dify-app    # continue from this task (keeps earlier tasks)
    python scripts/auto_setup.py --only dify-app    # run one task again
    python scripts/auto_setup.py --resume           # keep the existing system (ทำต่อจากระบบเดิม)
    python scripts/auto_setup.py --list             # show the tasks and which ones are done

Tasks (each one checks the login first; a platform that is already signed in goes
straight on). A task can be run again on its own: it first removes what an earlier
try of that task left behind. Done tasks are written to .setup.progress.json.

Stops at the first task that fails, and prints the command to continue from it.
Never prints secrets.
"""
import argparse
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import List, Tuple

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def python_cmd(exe: str = None, root: Path = None) -> str:
    """The python to type in a "continue with" message: the project .venv one (e.g. .venv\\Scripts\\python),
    not a bare "python", which may be another Python without the packages."""
    exe, root = Path(exe or sys.executable), Path(root or ROOT)
    try:
        rel = exe.resolve().relative_to(root.resolve())
    except (ValueError, OSError):
        return "python"
    return str(rel.with_suffix("")) if rel.suffix.lower() == ".exe" else str(rel)
PROGRESS = ROOT / ".setup.progress.json"

# (task id, Thai title, script + args)
TASKS: List[Tuple[str, str, List[str]]] = [
    ("crawl", "ดึงข้อมูลสินค้าจากเว็บ", ["crawl_jongstit.py"]),
    ("openrouter", "OpenRouter API Key", ["openrouter_key.py"]),
    ("knowledge-check", "เตรียมไฟล์ Knowledge สำหรับ Dify + ตรวจก่อนอัปโหลด", ["knowledge_check.py"]),
    ("line", "LINE: Official Account + Messaging API + secret/token", ["line_setup.py"]),
    ("dify-reset", "Dify: ลบของเดิม", ["dify_setup.py", "--only", "reset"]),
    ("dify-models", "Dify: ตั้งค่าโมเดล OpenRouter", ["dify_setup.py", "--only", "models"]),
    ("dify-knowledge", "Dify: สร้าง Knowledge", ["dify_setup.py", "--only", "knowledge"]),
    ("dify-app", "Dify: สร้าง Chatflow", ["dify_setup.py", "--only", "app"]),
    ("dify-plugin", "Dify: ติดตั้ง plugin", ["dify_setup.py", "--only", "plugin"]),
    ("dify-endpoint", "Dify: endpoint (ใส่ค่า LINE)", ["dify_setup.py", "--only", "endpoint"]),
    ("line-webhook", "LINE: ตั้ง webhook เป็น Dify endpoint + ตรวจสอบ", ["line_setup.py", "--webhook"]),
]
IDS = [t[0] for t in TASKS]


def load_done(path: Path = PROGRESS) -> List[str]:
    try:
        return [t for t in json.loads(path.read_text(encoding="utf-8")).get("done", []) if t in IDS]
    except (OSError, ValueError, AttributeError):
        return []


def load_run(path: Path = PROGRESS) -> str:
    try:
        return json.loads(path.read_text(encoding="utf-8")).get("run", "")
    except (OSError, ValueError, AttributeError):
        return ""


def save_done(done: List[str], path: Path = PROGRESS, run_id: str = "") -> None:
    path.write_text(json.dumps({"run": run_id, "done": done}, ensure_ascii=False, indent=2), encoding="utf-8")


STALL_SECONDS = 180
SHOTS = ROOT / "screenshot" / "setup"


STATUS = ROOT / ".setup.status.json"
_status: dict = {}


def set_status(path: Path = None, **fields) -> None:
    """The live status of the run in .setup.status.json (read by scripts/setup_status.py), so the
    user or the agent can always see which task is running and whether it is stuck."""
    _status.update(fields)
    _status["updated"] = time.time()
    _status.setdefault("pid", os.getpid())
    try:
        (path or STATUS).write_text(json.dumps(_status, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        pass


def run_log(line: str) -> None:
    """Every output line of every task, with time, in screenshot/setup/<run>/log.txt
    (for the full manual and troubleshooting; the scripts never print secrets)."""
    if line.startswith("STALLED"):
        set_status(state="stalled", stalled_line=line)
    elif line.strip() and not line.startswith(("===", "---", "STOPPED")):
        recent = (_status.get("recent") or [])[-19:] + [[time.time(), line[:300]]]
        set_status(state="running", last_line=line[:300], last_output=time.time(), recent=recent)
    run_id = os.environ.get("SETUP_RUN")
    if not run_id:
        return
    try:
        folder = SHOTS / run_id
        folder.mkdir(parents=True, exist_ok=True)
        with open(folder / "log.txt", "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} [{os.environ.get('SETUP_TASK', '')}] {line}\n")
    except OSError:
        pass


def watched_call(cmd, cwd, stall=STALL_SECONDS, say=print) -> int:
    """Run a task, pass its output on, and print 'STALLED: ...' every `stall` seconds
    without new output, so whoever watches (the main agent) can step in."""
    proc = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, encoding="utf-8", errors="replace",
                            env={**os.environ, "PYTHONUNBUFFERED": "1", "PYTHONUTF8": "1",
                                 "PYTHONIOENCODING": "utf-8"})
    last = {"t": time.time(), "line": ""}

    def pump():
        for line in proc.stdout:
            last["t"], last["line"] = time.time(), line.rstrip()
            say(line.rstrip(), flush=True)
            run_log(line.rstrip())

    reader = threading.Thread(target=pump, daemon=True)
    reader.start()
    while proc.poll() is None:
        time.sleep(1)
        quiet = time.time() - last["t"]
        if quiet >= stall:
            say(f"STALLED: no output for {int(quiet)}s; last line: {last['line'][:200]}", flush=True)
            run_log(f"STALLED: no output for {int(quiet)}s")
            last["t"] = time.time()
    reader.join(timeout=5)
    return proc.returncode


def command(task_args: List[str], args) -> List[str]:
    cmd = list(task_args)
    if cmd[0] == "dify_setup.py":
        cmd += ["--dify-url", args.dify_url] + (["--resume"] if args.resume else [])
    if cmd[0] == "crawl_jongstit.py" and args.resume:
        cmd.append("--offline")
    return cmd


def run(argv=None, runner=watched_call, progress: Path = PROGRESS) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="Run the full setup (crawl, OpenRouter, Dify) as tasks")
    ap.add_argument("--dify-url", default="https://cloud.dify.ai")
    ap.add_argument("--resume", action="store_true", help="keep the existing system (no reset)")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--continue", dest="cont", action="store_true", help="continue from the first task not done")
    g.add_argument("--from", dest="start", choices=IDS, help="continue from this task")
    g.add_argument("--only", choices=IDS, help="run this one task again")
    g.add_argument("--list", action="store_true", help="list the tasks and which are done")
    args = ap.parse_args(argv)

    done = load_done(progress)
    if args.list:
        for i, (tid, title, _) in enumerate(TASKS, 1):
            print(f"{i}. [{'x' if tid in done else ' '}] {tid:15} {title}")
        return 0
    if args.only:
        todo = [args.only]
    elif args.start:
        todo = IDS[IDS.index(args.start):]
    elif args.cont:
        todo = [t for t in IDS if t not in done]
    else:                      # a new run of the master prompt = reset
        todo, done = list(IDS), []
    # screenshots of one run (and of the tasks continued later) go to screenshot/setup/<run>/
    continuing = bool(args.only or args.start or args.cont)
    run_id = (load_run(progress) if continuing else "") or time.strftime("%Y%m%d-%H%M%S")
    os.environ["SETUP_RUN"] = run_id
    done = [t for t in done if t not in todo]
    save_done(done, progress, run_id)
    _status.clear()
    set_status(state="running", run=run_id, pid=os.getpid(), started=time.time(), todo=todo, done=list(done),
               total=len(TASKS))

    mode = "resume" if args.resume else ("continue" if (args.only or args.start or args.cont) else "reset and build again")
    print(f"Auto setup: {mode}; {len(todo)} of {len(TASKS)} tasks: {', '.join(todo) or 'nothing left'}", flush=True)
    for tid in todo:
        i = IDS.index(tid) + 1
        title, task_args = TASKS[i - 1][1], TASKS[i - 1][2]
        print(f"\n=== task {i}/{len(TASKS)} {tid}: {title} ===", flush=True)
        os.environ["SETUP_TASK"] = tid
        set_status(state="running", python=python_cmd(), task=tid, index=i, total=len(TASKS), title=title, task_started=time.time(),
                   last_line="", last_output=time.time(), recent=[])
        run_log(f"=== task {i}/{len(TASKS)} {tid}: {title} ===")
        t0 = time.time()
        cmd = command(task_args, args)
        code = runner([sys.executable, str(HERE / cmd[0]), *cmd[1:]], cwd=str(ROOT))
        if code != 0:
            run_log(f"STOPPED, exit code {code}")
            nxt = f"{python_cmd()} scripts/auto_setup.py --from {tid}"
            set_status(state="failed", exit_code=code, next_command=nxt)
            print(f"\nSTOPPED at task {i}/{len(TASKS)} {tid} ({title}), exit code {code}.\n"
                  f"Fix the problem, then continue from this task:\n"
                  f"  {nxt}")
            return code
        done.append(tid)
        save_done(done, progress, run_id)
        print(f"--- task {tid} done in {time.time() - t0:.0f}s ---", flush=True)
        run_log(f"--- task {tid} done in {time.time() - t0:.0f}s ---")
        set_status(done=list(done))
    from dify_setup import CLASS_FILE, class_mode
    exercise = class_mode()
    set_status(state="done", task="", finished=time.time(), class_exercise=exercise)
    print(f"\nALL TASKS DONE (screenshots: screenshot/setup/{run_id}/)")
    if exercise:
        # class mode: the FAQ file was held back for the learners; the AI stops here (START.MD / setup.md)
        print(f"STOP FOR USER: class exercise: upload docs/knowledge/dify/class/{CLASS_FILE} into the Knowledge "
              f"yourself, then check with: {python_cmd()} scripts/class_check.py", flush=True)
    if runner is watched_call:
        # the shared project Chrome stays open through all tasks; close it only now
        from browser_util import quit_chrome
        quit_chrome()
    return 0


if __name__ == "__main__":
    sys.exit(run())
