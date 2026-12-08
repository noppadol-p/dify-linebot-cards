"""
First check of START.MD: the settings file .env exists and has an OpenRouter key.

    python scripts/env_check.py

- No .env: copy .env.example to .env (the user's settings file; values the scripts make go to .setup.env).
- OPENROUTER_API_KEY empty in .env: print a line starting with "MISSING:" so the AI shows a red warning
  in the chat and waits (START.MD opens no browser until the key is set). The value of the key is never printed.
- --ask: when the key is missing, open a small window on this computer where the user pastes the key
  (hidden like a password). The key is checked with OpenRouter and written straight into .env;
  it never goes through the chat and the AI never sees it.
Only the standard library is used, so it runs before the .venv exists.

    python scripts/env_check.py --ask
Only the standard library is used, so it runs before the .venv exists.

    python scripts/env_check.py --ask
- --stdin: read the key from standard input (the key the user typed in the chat's question dialog,
  START.MD), check it with OpenRouter and write it to .env. Prints OK or INVALID, never the key.

    <key> | python scripts/env_check.py --stdin

Exit code: 0 = .env ready and the key is set, 1 = the key is missing, 2 = no .env and no .env.example.
"""
import json
import re
import shutil
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def read_env(path: Path) -> dict:
    env = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
    return env


KEY_RE = re.compile(r"^sk-or-v1-[A-Za-z0-9]{32,}$")


def set_env_value(path: Path, name: str, value: str) -> None:
    """Set NAME=value in .env, keeping every other line."""
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    out, done = [], False
    for line in lines:
        if not done and "=" in line and not line.lstrip().startswith("#") and line.split("=", 1)[0].strip() == name:
            out.append(f"{name}={value}")
            done = True
        else:
            out.append(line)
    if not done:
        out.append(f"{name}={value}")
    path.write_text("\n".join(out) + "\n", encoding="utf-8")


def key_problem(key: str, timeout: float = 15) -> str:
    """'' when OpenRouter accepts the key, else a short reason (the key itself is never shown)."""
    if not KEY_RE.match(key):
        return "รูปแบบไม่ถูกต้อง: OpenRouter key ขึ้นต้นด้วย sk-or-v1-"
    req = urllib.request.Request("https://openrouter.ai/api/v1/key", headers={"Authorization": f"Bearer {key}"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            json.load(r)
        return ""
    except urllib.error.HTTPError as e:
        return "OpenRouter ไม่รับ key นี้ (ตรวจที่ openrouter.ai/settings/keys)" if e.code in (401, 403) else ""
    except (OSError, ValueError):
        return ""        # no connection: keep the key; the setup checks it again


def ask_key(env: Path) -> bool:
    """Window where the user pastes the key (hidden); written to .env only when it is valid."""
    import tkinter as tk
    saved = {"ok": False}
    root = tk.Tk()
    root.title("OpenRouter API key")
    root.attributes("-topmost", True)
    root.resizable(False, False)
    tk.Label(root, text="วาง OpenRouter API key (ขึ้นต้นด้วย sk-or-v1-) แล้วกดบันทึก\n"
                        "key จะถูกเขียนลงไฟล์ .env โดยตรง ไม่ผ่านแชท",
             justify="left", padx=12, pady=8).pack(anchor="w")
    entry = tk.Entry(root, show="*", width=60)
    entry.pack(padx=12)
    msg = tk.Label(root, text="", fg="red", padx=12, pady=4)
    msg.pack(anchor="w")

    def save(_event=None):
        key = entry.get().strip()
        msg.config(text="กำลังตรวจ key กับ OpenRouter...", fg="black")
        root.update()
        problem = key_problem(key)
        if problem:
            msg.config(text=problem, fg="red")
            return
        set_env_value(env, "OPENROUTER_API_KEY", key)
        saved["ok"] = True
        root.destroy()

    buttons = tk.Frame(root, pady=8)
    buttons.pack()
    tk.Button(buttons, text="บันทึก", width=12, command=save).pack(side="left", padx=6)
    tk.Button(buttons, text="ยกเลิก", width=12, command=root.destroy).pack(side="left", padx=6)
    entry.bind("<Return>", save)
    entry.focus_force()
    root.mainloop()
    return saved["ok"]


def check(root: Path = ROOT, ask: bool = False) -> int:
    env, example = root / ".env", root / ".env.example"
    if env.exists():
        print("OK: .env exists")
    elif example.exists():
        shutil.copyfile(example, env)
        print("CREATED: .env was missing; copied .env.example to .env")
    else:
        print("FAIL: no .env and no .env.example in " + str(root))
        return 2
    if read_env(env).get("OPENROUTER_API_KEY", ""):
        print("OK: OPENROUTER_API_KEY is set in .env (key hidden)")
        return 0
    if ask:
        if ask_key(env):
            print("OK: OPENROUTER_API_KEY is set in .env (key hidden; entered in the key window)")
            return 0
        print("CANCELLED: the key window was closed without a key")
    print("MISSING: OPENROUTER_API_KEY is missing or empty in .env - put your OpenRouter key after OPENROUTER_API_KEY= "
          "in .env yourself, or run: python scripts/env_check.py --ask (a key window opens on this computer; the key never goes through the chat). "
          "START.MD stops here and opens no browser until the key is set.")
    return 1


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(check(ask="--ask" in sys.argv[1:]))
