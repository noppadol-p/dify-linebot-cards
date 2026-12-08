"""
Readiness check for running this plugin against Dify (remote debug).

Used by docs/prompts/setup.md: an AI assistant (Claude Desktop) runs this script,
fixes what it reports, and runs it again until every check passes.

    python scripts/readiness_check.py            # check only
    python scripts/readiness_check.py --fix      # also create .env / add GEVENT_RESOLVER on Windows
    python scripts/readiness_check.py --json     # machine-readable result

Standard library only, so it runs before dependencies are installed.
It never prints REMOTE_INSTALL_KEY. Exit code 0 = no FAIL.
"""
import argparse
import importlib.util
import json
import os
import shutil
import socket
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Dict, List

PASS, FAIL, WARN, SKIP = "PASS", "FAIL", "WARN", "SKIP"
REQUIRED_KEYS = ("INSTALL_METHOD", "REMOTE_INSTALL_HOST", "REMOTE_INSTALL_PORT", "REMOTE_INSTALL_KEY")
REQUIRED_MODULES = ("dify_plugin", "werkzeug", "gevent", "requests", "markdown_it")
MIN_PYTHON = (3, 12)


@dataclass
class Check:
    name: str
    status: str
    detail: str
    fix: str = ""


def read_env(path: Path) -> Dict[str, str]:
    """Parse KEY=VALUE lines; ignores comments and blank lines."""
    env: Dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def debug_env(root: Path) -> Dict[str, str]:
    """Remote-debug values: scripts/fetch_debug_key.py writes them to .setup.env (generated); a value in .env wins."""
    env: Dict[str, str] = {}
    for name in (".setup.env", ".env"):
        if (root / name).exists():
            env.update({k: v for k, v in read_env(root / name).items() if v})
    return env


def is_placeholder(value: str) -> bool:
    return not value or "*" in value or value.lower() in ("your-key", "changeme", "xxx")


def check_python(version=sys.version_info) -> Check:
    v = f"{version[0]}.{version[1]}"
    if tuple(version[:2]) >= MIN_PYTHON:
        return Check("python", PASS, f"Python {v}")
    return Check("python", FAIL, f"Python {v} is too old",
                 "Install Python 3.12 or newer from python.org, then create the .venv again")


def check_env_file(root: Path, fix: bool = False) -> Check:
    env, example = root / ".env", root / ".env.example"
    if env.exists():
        return Check("env_file", PASS, ".env exists")
    if fix and example.exists():
        shutil.copyfile(example, env)
        return Check("env_file", PASS, "created .env from .env.example")
    return Check("env_file", FAIL, ".env not found", "Rename .env.example to .env (or run with --fix)")


def check_env_values(root: Path) -> Check:
    env = debug_env(root)
    missing = [k for k in REQUIRED_KEYS if not env.get(k)]
    if missing:
        return Check("env_values", FAIL, "missing: " + ", ".join(missing),
                     "Run: <venv python> scripts/fetch_debug_key.py (or copy Host, Port and Key from Dify: Plugins > Debug)")
    problems = []
    if env["INSTALL_METHOD"] != "remote":
        problems.append("INSTALL_METHOD must be remote")
    if not env["REMOTE_INSTALL_PORT"].isdigit():
        problems.append("REMOTE_INSTALL_PORT must be a number")
    if is_placeholder(env["REMOTE_INSTALL_KEY"]):
        problems.append("REMOTE_INSTALL_KEY is still the example placeholder")
    if problems:
        return Check("env_values", FAIL, "; ".join(problems),
                     "Run: <venv python> scripts/fetch_debug_key.py (it writes the Key from Dify: Plugins > Debug to .setup.env)")
    return Check("env_values", PASS, f"host {env['REMOTE_INSTALL_HOST']}:{env['REMOTE_INSTALL_PORT']}, key set (hidden)")


def check_windows_gevent(root: Path, fix: bool = False, platform: str = sys.platform) -> Check:
    if not platform.startswith("win"):
        return Check("windows_gevent", SKIP, "not Windows")
    if os.environ.get("GEVENT_RESOLVER") == "block":
        return Check("windows_gevent", PASS, "GEVENT_RESOLVER=block set in environment")
    if debug_env(root).get("GEVENT_RESOLVER") == "block":
        return Check("windows_gevent", PASS, "GEVENT_RESOLVER=block in .env / .setup.env")
    main = root / "main.py"
    if main.exists() and 'setdefault("GEVENT_RESOLVER", "block")' in main.read_text(encoding="utf-8"):
        return Check("windows_gevent", PASS, "main.py sets GEVENT_RESOLVER=block on Windows")
    if fix:
        path = root / ".setup.env"
        text = path.read_text(encoding="utf-8") if path.exists() else ""
        sep = "" if text.endswith("\n") or not text else "\n"
        path.write_text(text + sep + "GEVENT_RESOLVER=block\n", encoding="utf-8")
        return Check("windows_gevent", PASS, "added GEVENT_RESOLVER=block to .setup.env")
    return Check("windows_gevent", FAIL, "GEVENT_RESOLVER=block missing (plugin can crash on Windows)",
                 "Add the line GEVENT_RESOLVER=block to .setup.env (or run with --fix)")


def check_dependencies() -> Check:
    missing = [m for m in REQUIRED_MODULES if importlib.util.find_spec(m) is None]
    where = "virtual env" if sys.prefix != getattr(sys, "base_prefix", sys.prefix) else "system Python (not a .venv)"
    if missing:
        return Check("dependencies", FAIL, f"missing in {where}: " + ", ".join(missing),
                     "Create .venv, then run: <venv python> -m pip install -r requirements-setup.txt")
    status = PASS if where == "virtual env" else WARN
    return Check("dependencies", status, f"all installed ({where})",
                 "" if status == PASS else "Prefer a project .venv so other projects are not affected")


def check_tests(root: Path) -> Check:
    if importlib.util.find_spec("pytest") is None:
        return Check("tests", FAIL, "pytest not installed", "Run: <venv python> -m pip install -r requirements-setup.txt")
    proc = subprocess.run([sys.executable, "-m", "pytest", "tests", "-q", "-p", "no:cacheprovider"],
                          cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
    last = (proc.stdout.strip().splitlines() or ["(no output)"])[-1]
    if proc.returncode == 0:
        return Check("tests", PASS, last)
    return Check("tests", FAIL, last, "Read the failing test output: <venv python> -m pytest tests -q")


def check_dify_reachable(root: Path, timeout: float = 5.0) -> Check:
    env = debug_env(root)
    host, port = env.get("REMOTE_INSTALL_HOST", ""), env.get("REMOTE_INSTALL_PORT", "")
    if not host or not port.isdigit():
        return Check("dify_reachable", SKIP, "host/port not set")
    try:
        with socket.create_connection((host, int(port)), timeout=timeout):
            return Check("dify_reachable", PASS, f"{host}:{port} reachable")
    except OSError as e:
        return Check("dify_reachable", FAIL, f"cannot reach {host}:{port} ({e.__class__.__name__})",
                     "Check internet/firewall and that Host and Port match Dify: Plugins > Debug")


def run_checks(root: Path, fix: bool = False, run_tests: bool = True, online: bool = True) -> List[Check]:
    checks = [check_python(), check_env_file(root, fix), check_env_values(root),
              check_windows_gevent(root, fix), check_dependencies()]
    checks.append(check_tests(root) if run_tests else Check("tests", SKIP, "skipped (--skip-tests)"))
    checks.append(check_dify_reachable(root) if online else Check("dify_reachable", SKIP, "skipped (--offline)"))
    return checks


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # Windows consoles default to a code page
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--fix", action="store_true", help="create .env and add GEVENT_RESOLVER on Windows")
    ap.add_argument("--skip-tests", action="store_true")
    ap.add_argument("--offline", action="store_true", help="skip the network check")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    root = Path(__file__).resolve().parent.parent
    checks = run_checks(root, args.fix, not args.skip_tests, not args.offline)
    if args.json:
        print(json.dumps([asdict(c) for c in checks], ensure_ascii=False, indent=2))
    else:
        for c in checks:
            print(f"[{c.status}] {c.name}: {c.detail}" + (f"\n       fix: {c.fix}" if c.fix and c.status != PASS else ""))
        failed = sum(c.status == FAIL for c in checks)
        print("READY" if not failed else f"NOT READY: {failed} check(s) failed")
    return 1 if any(c.status == FAIL for c in checks) else 0


if __name__ == "__main__":
    sys.exit(main())
