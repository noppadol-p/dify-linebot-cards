"""
Live status of the automatic setup (scripts/auto_setup.py), in Thai, for the user and the agent.

    python scripts/setup_status.py            # status now
    python scripts/setup_status.py --watch    # print again whenever something changes (Ctrl+C to stop)
    python scripts/setup_status.py --json     # for scripts / the agent

It reads .setup.status.json (written by auto_setup on every output line) and decides:
  - running   : output keeps coming, or a known long step is moving (indexing chunks, a planned wait)
  - waiting   : a planned wait (rate limit back-off) or the user has to do something (Google password)
  - stalled   : no output and no progress for too long
  - dead      : the status says running but the process is gone (crashed or closed without a word)
  - failed    : a task stopped; shows the known cause, the fix and the command to continue
  - done      : all tasks finished (class mode: then the learners' FAQ exercise, see class_check.py)
Exit code: 0 running/waiting/done, 1 failed/dead, 2 stalled, 3 no run found.
"""
import argparse
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent
STATUS = ROOT / ".setup.status.json"
STALL_AFTER = 180           # seconds without output or progress

# known problems: (pattern in the output, cause, what the system does / what to do) — Thai for the user
KNOWN = [
    (r"Vector storage is estimated .* (\d+) MB limit",
     "Dify ยังนับพื้นที่ vector ที่จองไว้จากรอบก่อน (จองค้าง 30 นาที นับใหม่ทุกครั้งที่อัปโหลด)",
     "หยุดอัปโหลดอย่างน้อย 30 นาที (อย่าลองซ้ำทันที) แล้วทำต่อ --from dify-knowledge; Knowledge เก่าถูกลบตอน reset แล้ว"),
    (r"knowledge base request rate limit|rate limit of this plan",
     "Dify แพ็กเกจฟรีจำกัดจำนวนครั้งต่อนาที", "ระบบรอ 60 วินาทีแล้วลองใหม่เอง"),
    (r"does not support batch upload", "Dify แพ็กเกจฟรีไม่ให้อัปโหลดหลายไฟล์พร้อมกัน", "ระบบเพิ่มทีละไฟล์เอง"),
    (r"openrouter\.ai/api/v1/embeddings.*429|429 Client Error.*embeddings",
     "OpenRouter key ฟรีใช้ครบโควตาต่อวัน", "เติมเครดิต OpenRouter แล้วใส่ key ใน .env (OPENROUTER_API_KEY) แล้วทำต่อ --from openrouter"),
    (r"rate-limited upstream|is busy upstream", "โมเดลฟรีมีคนใช้เยอะ", "ระบบลองโมเดลถัดไปในรายการ หรือรอแล้วลองใหม่"),
    (r"too many requests \(429\)", "เว็บแจ้งว่ากดถี่เกินไป", "ระบบรอเอง (60 วินาทีขึ้นไป) ห้ามสั่งรันใหม่ทันที"),
    (r"already exists", "มีของค้างจากรอบก่อน", "ทำ task นี้ซ้ำ (--only <task>) ระบบจะลบของค้างก่อน"),
    (r"OPENROUTER_API_KEY .*(missing|does not work)", "OpenRouter key ไม่มีหรือใช้ไม่ได้",
     "ตรวจ OPENROUTER_API_KEY ใน .env หรือลบออกเพื่อให้ระบบสร้าง key ใหม่"),
    (r"timed out waiting for the (Dify|OpenRouter) sign-in", "รอ login นานเกินไป",
     "ดูหน้าต่าง Chrome ว่าค้างหน้าไหน login ให้เสร็จ แล้วทำต่อ --from <task>"),
    (r"Target page, context or browser has been closed", "หน้าต่าง Chrome ถูกปิดระหว่างทำงาน", "ทำต่อ --from <task>"),
    (r"owner or an admin", "บัญชี Dify ไม่ใช่ owner/admin", "login Dify ด้วยบัญชีเจ้าของ workspace"),
]
# the user has to do something
USER_ACTION = [
    (r"google: waiting for the user to sign in", "กรอกอีเมล/รหัสผ่าน Google ในหน้าต่าง Chrome (ครั้งแรกครั้งเดียว)"),
    (r"reCAPTCHA asks for a check", "ทำ reCAPTCHA ในแถบ LINE ของหน้าต่าง Chrome (ระบบรอ 5 นาที)"),
    (r"WAITING FOR USER: Dify is not signed in", "login Dify เองในแถบ Dify ของ Chrome ระบบไม่ login Dify ให้อัตโนมัติ (หรือรัน START.MD ตรวจใหม่)"),
]
CLASS_ACTION = ("แบบฝึกหัดในคลาส: อัปโหลด docs/knowledge/dify/class/faq.md เข้า Knowledge เอง "
                "แล้วตรวจด้วย scripts/class_check.py")
WAIT = re.compile(r"waiting (\d+) s")
PROGRESS = re.compile(r"(\d+)/(\d+)")


def pid_alive(pid: Optional[int]) -> Optional[bool]:
    if not pid:
        return None
    if os.name == "nt":
        import ctypes
        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x1000, False, int(pid))          # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        code = ctypes.c_ulong()
        ok = k.GetExitCodeProcess(h, ctypes.byref(code))
        k.CloseHandle(h)
        return bool(ok) and code.value == 259               # STILL_ACTIVE
    try:
        os.kill(int(pid), 0)
        return True
    except OSError:
        return False


def last_progress(recent: List) -> Optional[Dict]:
    """The newest 'x/y' counter in the output, and how fast it moves (for an ETA)."""
    points = []
    for t, line in recent or []:
        nums = PROGRESS.findall(line)
        if nums:
            done, total = map(int, nums[-1])
            points.append((t, done, total, line))
    if not points:
        return None
    t1, d1, tot, line = points[-1]
    out = {"done": d1, "total": tot, "line": line, "rate": None}
    same = [p for p in points if p[2] == tot and p[1] < d1]
    if same and t1 > same[0][0]:
        out["rate"] = (d1 - same[0][1]) / (t1 - same[0][0])       # items per second
    return out


def diagnose(st: Dict, now: float = None, alive=pid_alive) -> Dict:
    now = now or time.time()
    if not st:
        return {"state": "none", "say": "ยังไม่มีการรัน auto_setup (ไม่พบ .setup.status.json)"}
    state = st.get("state", "running")
    quiet = now - (st.get("last_output") or st.get("updated") or now)
    recent = st.get("recent") or []
    text = "\n".join(line for _, line in recent) + "\n" + (st.get("last_line") or "")
    info = {"state": state, "task": st.get("task"), "index": st.get("index"), "total": st.get("total"),
            "title": st.get("title"), "quiet_s": int(quiet), "last_line": st.get("last_line", "")}
    known = next(((cause, fix) for pat, cause, fix in KNOWN if re.search(pat, text, re.I)), None)
    if known:
        info["cause"], info["fix"] = known

    if state == "done":
        info["say"] = "เสร็จครบทุก task แล้ว"
        if st.get("class_exercise"):     # class mode: the learners upload the FAQ file themselves
            info["user_action"] = CLASS_ACTION
            info["say"] += " รอผู้เรียน: " + CLASS_ACTION
        return info
    if state == "failed":
        info["say"] = f"หยุดที่ task {st.get('index')}/{st.get('total')} {st.get('task')}"
        info["next"] = st.get("next_command")
        return info
    if alive(st.get("pid")) is False:
        info["state"] = "dead"
        info["next"] = f"{st.get('python') or 'python'} scripts/auto_setup.py --from {st.get('task')}"
        info["say"] = f"โปรแกรมหยุดไปแล้วโดยไม่ได้แจ้ง (task {st.get('task')}) ทำต่อด้วย: {info['next']}"
        return info
    for pat, todo in USER_ACTION:
        if re.search(pat, st.get("last_line", ""), re.I):
            info["state"] = "waiting"
            info["user_action"] = todo
            info["say"] = "รอผู้ใช้: " + todo
            return info
    wait = WAIT.search(st.get("last_line", ""))
    if wait and quiet < int(wait.group(1)) + 60:
        info["state"] = "waiting"
        info["say"] = f"รอตามแผน {wait.group(1)} วินาที ({info.get('cause') or 'ระบบรอเอง'}) ผ่านไป {int(quiet)} วินาที"
        return info
    prog = last_progress(recent)
    if prog:
        info["progress"] = f"{prog['done']}/{prog['total']}"
        if prog["rate"]:
            left = (prog["total"] - prog["done"]) / prog["rate"]
            info["eta_s"] = int(left)
    if quiet >= STALL_AFTER or state == "stalled":
        info["state"] = "stalled"
        info["say"] = (f"ค้าง: task {st.get('task')} ไม่มีความคืบหน้ามา {int(quiet // 60)} นาที "
                       f"(บรรทัดล่าสุด: {st.get('last_line', '')[:120]})")
        return info
    info["state"] = "running"
    info["say"] = f"กำลังทำ task {st.get('index')}/{st.get('total')} {st.get('task')}: {st.get('title')}"
    return info


def render(info: Dict) -> str:
    icon = {"running": "⏳", "waiting": "⏸", "stalled": "⚠️", "dead": "❌", "failed": "❌", "done": "✅",
            "none": "-"}.get(info["state"], "?")
    lines = [f"{icon} {info['say']}"]
    if info.get("progress"):
        eta = f", เหลืออีกประมาณ {max(1, info['eta_s'] // 60)} นาที" if info.get("eta_s") else ""
        lines.append(f"   ความคืบหน้า {info['progress']}{eta}")
    if info["state"] not in ("done", "none") and info.get("last_line"):
        lines.append(f"   บรรทัดล่าสุด ({info.get('quiet_s', 0)} วินาทีที่แล้ว): {info['last_line'][:160]}")
    if info.get("cause"):
        lines.append(f"   สาเหตุที่รู้จัก: {info['cause']} → {info['fix']}")
    if info.get("next"):
        lines.append(f"   ทำต่อ: {info['next']}")
    return "\n".join(lines)


EXIT = {"running": 0, "waiting": 0, "done": 0, "failed": 1, "dead": 1, "stalled": 2, "none": 3}


def load(path: Path = STATUS) -> Dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="Status of the automatic setup")
    ap.add_argument("--watch", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--every", type=int, default=15, help="seconds between checks with --watch")
    args = ap.parse_args(argv)
    last = None
    while True:
        info = diagnose(load())
        out = json.dumps(info, ensure_ascii=False) if args.json else render(info)
        key = (info["state"], info.get("task"), info.get("progress"), info.get("say"))
        if not args.watch:
            print(out)
            return EXIT.get(info["state"], 0)
        if key != last:
            print(time.strftime("%H:%M:%S ") + out, flush=True)
            last = key
        if info["state"] in ("done", "failed", "dead", "none"):
            return EXIT.get(info["state"], 0)
        time.sleep(args.every)


if __name__ == "__main__":
    sys.exit(main())
