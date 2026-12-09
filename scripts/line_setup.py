"""
LINE settings for the bot, done in the browser (the project Chrome, its own tab):

    python scripts/line_setup.py              # task "line": OA + Messaging API + secret + token -> .setup.env
    python scripts/line_setup.py --webhook    # task "line-webhook": set LINE_WEBHOOK_URL in LINE, Use webhook on, verify

1. Find the LINE Official Account named LINE_CHANNEL_NAME (empty = LINE_DISPLAY_NAME) in the OA Manager.
   Other accounts (e.g. an old "Jong Stit Demo") are never touched.
2. None: create it once at entry.line.biz (LINE_OA_EMAIL, else the first Gmail account signed in to the
   project Chrome; LINE_OA_COMPANY; LINE_OA_CATEGORY_GROUP / LINE_OA_CATEGORY).
3. Enable the Messaging API under the provider named LINE_OA_COMPANY (created by LINE if missing).
4. Read the Channel ID and Channel secret, issue the long-lived channel access token, turn the greeting
   message off and write LINE_CHANNEL_SECRET / LINE_CHANNEL_ACCESS_TOKEN / LINE_CHANNEL_ID to .setup.env.
   Values are never printed; screens that show them are captured masked (snap(mask=True)).
"""
import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Dict, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dify_setup import ENV_FILE, SETUP_ENV, display_name, read_env, read_settings  # noqa: E402
from fetch_debug_key import update_env  # noqa: E402

ENTRY = "https://entry.line.biz/form/entry/unverified"
MANAGER = "https://manager.line.biz/"
CONSOLE = "https://developers.line.biz/console/"
CHOOSER = "https://accounts.google.com/AccountChooser"
API = "https://api.line.me/v2/bot/channel/webhook"

HEX32 = re.compile(r"\b[0-9a-f]{32}\b")
TOKEN = re.compile(r"[A-Za-z0-9+/=]{150,}")
CHANNEL_ID = re.compile(r"(?:แชนแนล ID|Channel ID)\s*\n?\s*(\d{8,12})", re.I)
OK_BUTTON = re.compile(r"^\s*(ตกลง|ยืนยัน|ยอมรับ|ส่ง|สมัคร|ถัดไป|OK|Agree|Confirm|Submit|Next|Apply)\s*$", re.I)
# entry form: "ตกลง" sends the form to the check page, "เสร็จสิ้น" creates the account
SEND_BUTTON = re.compile(r"^\s*(ตกลง|เสร็จสิ้น|OK|Done|Complete|Finish)\s*$", re.I)
DELETED_OA = re.compile(r"(บัญชีนี้ถูกลบแล้ว|This account has been deleted)", re.I)
ENABLE_API = re.compile(r"(ใช้\s*Messaging API|Enable Messaging API)", re.I)


def say(msg: str) -> None:
    print(msg, flush=True)


def settings(env_file: Path = None) -> Dict[str, str]:
    env = read_settings(env_file)
    return {
        "name": (env.get("LINE_CHANNEL_NAME") or "").strip() or display_name(env_file),
        "email": (env.get("LINE_OA_EMAIL") or "").strip(),
        "company": (env.get("LINE_OA_COMPANY") or "").strip() or "Jong Stit",
        "group": (env.get("LINE_OA_CATEGORY_GROUP") or "").strip() or "74",
        "category": (env.get("LINE_OA_CATEGORY") or "").strip() or "696",
        "webhook": (env.get("LINE_WEBHOOK_URL") or "").strip(),
        "token": (env.get("LINE_CHANNEL_ACCESS_TOKEN") or "").strip(),
        "channel_id": (env.get("LINE_CHANNEL_ID") or "").strip(),
    }


def find_secret(text: str) -> str:
    m = HEX32.search(text or "")
    return m.group(0) if m else ""


def find_channel_id(text: str) -> str:
    m = CHANNEL_ID.search(text or "")
    return m.group(1) if m else ""


def find_token(text: str) -> str:
    m = TOKEN.search(text or "")
    return m.group(0) if m else ""


# ── browser steps ──

def body(page) -> str:
    try:
        return page.locator("body").inner_text(timeout=5000)
    except Exception:
        return ""


def buttons(page) -> list:
    try:
        return page.evaluate("() => [...document.querySelectorAll('button,a[role=button],[role=button]')]"
                             ".filter(e => e.offsetWidth || e.offsetHeight).map(e => (e.innerText||'').trim().slice(0,40))")
    except Exception:
        return []


def click_text(page, pattern, scope=None) -> bool:
    loc = (scope or page).get_by_role("button", name=pattern)
    try:
        for i in range(loc.count()):
            b = loc.nth(i)
            if b.is_visible() and b.is_enabled():
                b.click(timeout=5000)
                return True
    except Exception:
        pass
    return False


def goto(page, url: str) -> None:
    """page.goto that survives a redirect started while loading (net::ERR_ABORTED): wait for the page it
    went to, and try once more when it did not move at all."""
    for attempt in range(2):
        try:
            page.goto(url, wait_until="load")
            return
        except Exception as e:
            if "ERR_ABORTED" not in str(e):
                raise
            try:
                page.wait_for_load_state("load", timeout=15000)
            except Exception:
                pass
            if page.url and page.url != "about:blank":
                return
            page.wait_for_timeout(3000)
    page.goto(url, wait_until="load")


def find_oa(page, name: str) -> str:
    """URL of the OA named exactly `name` in the OA Manager, or ''."""
    goto(page, MANAGER)
    page.wait_for_timeout(3000)
    links = page.evaluate("() => [...document.querySelectorAll('a')].map(a => "
                          "[(a.innerText||'').trim().split(String.fromCharCode(10))[0].trim(), a.href])")
    found = []
    for text, href in links:
        m = re.match(r"(https://manager\.line\.biz/account/@[^/?#]+)", href or "")
        if m and text == name and m.group(1) not in found:
            found.append(m.group(1))
    for url in found:
        # a deleted account stays in the list for a while (unmarked); only inside does it show "บัญชีนี้ถูกลบแล้ว": skip it
        goto(page, url)
        page.wait_for_timeout(2000)
        if not DELETED_OA.search(page.inner_text("body")):
            return url
    return ""


def google_email(page) -> str:
    """Email of the first Gmail account signed in to this Chrome (never printed)."""
    goto(page, CHOOSER)
    page.wait_for_timeout(2000)
    ids = page.evaluate("() => [...document.querySelectorAll('[data-identifier]')].map(e => e.getAttribute('data-identifier'))")
    gmail = [i for i in ids if i and i.lower().endswith("@gmail.com")]
    return (gmail or [i for i in ids if i and "@" in i] or [""])[0]


def create_oa(page, cfg: Dict[str, str], snap) -> None:
    if len(cfg["name"]) > 20:
        raise RuntimeError(f"LINE account names are at most 20 characters: {cfg['name']!r}")
    goto(page, ENTRY)
    page.wait_for_timeout(3000)
    if "entry.line.biz/form" not in page.url:
        raise RuntimeError("the LINE OA form did not open (sign in to LINE Business ID in the Chrome window first)")
    page.fill("input[name='bot.name']", cfg["name"])
    page.fill("input[name='account.email']", cfg["email"])
    page.select_option("select[name=legalCountryCode]", "TH")
    page.fill("input[name='account.name']", cfg["company"])
    page.select_option("select[name=category_group]", cfg["group"])
    page.wait_for_timeout(1500)
    page.select_option("select[name=category]", cfg["category"])
    snap(page, "line-oa-form-filled", mask=True)
    say("  LINE: OA form filled; sending")
    # form ("ตกลง") -> check page ("เสร็จสิ้น") -> done page; each button once
    for step in range(4):
        if page.locator("iframe[title*='recaptcha challenge' i]:visible").count():
            say("  LINE: reCAPTCHA asks for a check: please solve it in the Chrome window (waiting up to 5 min)")
            page.wait_for_function("() => !document.querySelector(\"iframe[title*='recaptcha challenge' i]\")"
                                   " || !document.querySelector(\"iframe[title*='recaptcha challenge' i]\").offsetParent",
                                   timeout=300000)
        if not click_text(page, SEND_BUTTON):
            break
        page.wait_for_timeout(4000)
        snap(page, f"line-oa-create-step{step + 1}", mask=True)
        if "entry.line.biz/form" not in page.url:
            break
    say("  LINE: OA form sent; buttons now: " + ", ".join(b for b in buttons(page) if b)[:200])


AGREE = re.compile(r"^\s*(ยอมรับ|Agree|I agree)\s*$", re.I)


def accept_data_terms(page, snap) -> bool:
    """A new OA first shows LINE's data-use agreement ("ข้อตกลงเกี่ยวกับการใช้ข้อมูล"); accept it once."""
    if not re.search(r"ข้อตกลงเกี่ยวกับการใช้ข้อมูล|Information use agreement|data use", body(page), re.I):
        return False
    snap(page, "line-oa-data-use-agreement")
    if click_text(page, AGREE):
        say("  LINE: accepted the data-use agreement of the new account (first time only)")
        page.wait_for_timeout(3000)
        return True
    return False


def enable_messaging_api(page, base: str, provider: str, snap) -> None:
    goto(page, base + "/setting/messaging-api")
    page.wait_for_timeout(3000)
    if accept_data_terms(page, snap):
        goto(page, base + "/setting/messaging-api")
        page.wait_for_timeout(3000)
    if find_channel_id(body(page)):
        return                      # already on
    snap(page, "line-messaging-api-off")
    if not click_text(page, ENABLE_API):
        raise RuntimeError("no 'Enable Messaging API' button; buttons: " + ", ".join(buttons(page))[:200])
    # this can take several minutes: print one progress line per step so auto_setup does not mistake it for stuck (STALLED)
    say("  LINE: enabling Messaging API (a few dialogs; this can take a few minutes)")
    for step in range(8):          # developer info -> provider -> privacy policy -> confirm
        page.wait_for_timeout(2500)
        dialog = page.locator("[role=dialog]:visible, .modal:visible").last
        scope = dialog if dialog.count() else page
        # pick the provider by name (radio label / option), else "create" it with that name
        try:
            label = scope.get_by_text(provider, exact=True)
            if label.count() and label.first.is_visible():
                label.first.click(timeout=3000)
            else:
                # no provider with that name yet: "สร้างโพรไวเดอร์" (create) and type the name;
                # never type into other boxes (privacy policy / terms URLs are optional, left empty)
                box = scope.locator("input[placeholder*='โพรไวเดอร์']:visible, input[placeholder*='provider' i]:visible")
                if box.count() and not box.first.input_value():
                    scope.get_by_text(re.compile(r"สร้างโพรไวเดอร์|Create a provider", re.I)).first.click(timeout=3000)
                    box.first.fill(provider)
        except Exception:
            pass
        snap(page, f"line-enable-messaging-api-step{step + 1}")   # no picture when the secret shows (snap checks)
        if not click_text(page, OK_BUTTON, scope):
            say(f"  LINE: Messaging API dialog {step + 1}: no more buttons to confirm")
            break
        say(f"  LINE: Messaging API dialog {step + 1}: confirmed")
        if find_channel_id(body(page)):
            break
    goto(page, base + "/setting/messaging-api")
    page.wait_for_timeout(3000)
    if not find_channel_id(body(page)):
        raise RuntimeError("Messaging API is still off; buttons: " + ", ".join(buttons(page))[:200])
    say("  LINE: Messaging API is on")


def issue_token(page, channel_id: str, snap) -> str:
    say("  LINE: reading the channel access token (LINE Developers console)")
    goto(page, f"{CONSOLE}channel/{channel_id}/messaging-api")
    page.wait_for_timeout(4000)
    token = find_token(body(page))
    if not token:
        click_text(page, re.compile(r"^\s*(Issue|ออก)\s*$", re.I))
        page.wait_for_timeout(4000)
        token = find_token(body(page))
    snap(page, "line-console-messaging-api", mask=True)
    return token


SWITCH_ROWS_JS = r"""() => [...document.querySelectorAll('shared-switch')].map(sw => {
  // the largest block around this switch that holds no other switch: its title + description
  let row = sw;
  while (row.parentElement && row.parentElement.querySelectorAll('shared-switch').length === 1) row = row.parentElement;
  return {label: (row.innerText || '').trim().replace(/\s+/g, ' ').slice(0, 200),
          on: sw.hasAttribute('checked') && sw.getAttribute('checked') !== 'false',
          disabled: sw.hasAttribute('disabled')};
})"""
GREETING = re.compile(r"^(ข้อความทักทายเพื่อนใหม่|Greeting message)", re.I)
AUTO_REPLY = re.compile(r"^(ข้อความตอบกลับอัตโนมัติ|Auto-reply message)", re.I)
WEBHOOK = re.compile(r"^\s*Webhook\b", re.I)


def switches(page) -> list:
    try:
        return page.evaluate(SWITCH_ROWS_JS)
    except Exception:
        return []


def set_switch(page, label, on: bool) -> str:
    """Turn a switch of OA Manager > Settings > Response settings on/off. Returns what happened."""
    for i, row in enumerate(switches(page)):
        m = label.search(row["label"])
        if not m:
            continue
        row["label"] = m.group(0).strip()
        if row["on"] == on:
            return f"{row['label']}: already {'on' if on else 'off'}"
        if row["disabled"]:
            return f"{row['label']}: cannot change yet (disabled)"
        page.locator("shared-switch").nth(i).click(timeout=5000)
        page.wait_for_timeout(1500)
        click_text(page, OK_BUTTON, page.locator("[role=dialog]:visible, .modal:visible").last)  # a confirm box, if any
        page.wait_for_timeout(1500)
        now = switches(page)[i]["on"] if i < len(switches(page)) else None
        return f"{row['label']}: {'on' if now else 'off'}"
    return f"switch {label.pattern!r} not found"


def response_settings(page, base: str, snap, webhook: bool = False) -> None:
    """The bot answers only through the webhook: greeting and auto-reply messages off (webhook on later)."""
    goto(page, base + "/setting/response")
    page.wait_for_timeout(4000)
    snap(page, "line-response-settings-before")
    todo = [(WEBHOOK, True)] if webhook else [(GREETING, False), (AUTO_REPLY, False)]
    for label, on in todo:
        say("  LINE: " + set_switch(page, label, on))
    snap(page, "line-response-settings-after")


# ── LINE Messaging API (with the token) ──

def line_api(method: str, path: str, token: str, data: Optional[dict] = None) -> dict:
    req = urllib.request.Request(API + path, method=method, headers={
        "Authorization": "Bearer " + token, "Content-Type": "application/json"},
        data=json.dumps(data).encode("utf-8") if data is not None else None)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = r.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"LINE API {path}: HTTP {e.code} {e.read().decode('utf-8', 'replace')[:200]}") from None
    return json.loads(raw) if raw.strip() else {}


def webhook_on(page, channel_id: str, snap) -> None:
    """'Use webhook' switch in the LINE Developers Console (the API cannot turn it on)."""
    goto(page, f"{CONSOLE}channel/{channel_id}/messaging-api")
    page.wait_for_timeout(4000)
    switch = page.locator("input[type=checkbox][name=active]").first     # "Use webhook"
    try:
        on = switch.is_checked() if switch.count() else None
    except Exception:
        on = None
    if on is False:
        # the checkbox itself is hidden behind a styled switch: click its label, else click it by script
        label = page.locator(f"label[for='{switch.get_attribute('id')}']")
        try:
            label.first.click(timeout=5000)
        except Exception:
            switch.evaluate("e => e.click()")
        page.wait_for_timeout(2500)
        if not switch.is_checked():
            raise RuntimeError("could not turn 'Use webhook' on in the LINE Developers Console")
    snap(page, "line-use-webhook-on", mask=True)
    say(f"  LINE: Use webhook {'was on' if on else 'turned on' if on is False else 'switch not found (check the picture)'}")


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="LINE Official Account + Messaging API settings")
    ap.add_argument("--webhook", action="store_true", help="set LINE_WEBHOOK_URL in LINE and verify it")
    args = ap.parse_args(argv)
    cfg = settings()

    from playwright.sync_api import sync_playwright
    from browser_util import close_chrome, launch_chrome, live_page, snap

    with sync_playwright() as pw:
        ctx = launch_chrome(pw)
        page = live_page(ctx)
        try:
            if args.webhook:
                if not (cfg["token"] and cfg["webhook"] and cfg["channel_id"]):
                    print("FAIL: LINE_CHANNEL_ACCESS_TOKEN / LINE_WEBHOOK_URL / LINE_CHANNEL_ID empty in .setup.env "
                          "(run the line and dify-endpoint tasks first)")
                    return 2
                line_api("PUT", "/endpoint", cfg["token"], {"endpoint": cfg["webhook"]})
                say("LINE: webhook URL set (Dify endpoint)")
                webhook_on(page, cfg["channel_id"], snap)
                base = find_oa(page, cfg["name"])
                if base:
                    response_settings(page, base, snap, webhook=True)
                result = line_api("POST", "/test", cfg["token"], {"endpoint": cfg["webhook"]})
                say(f"LINE: webhook verify: success={result.get('success')} status={result.get('statusCode')} "
                    f"{result.get('reason', '')}")
                if not result.get("success"):
                    print("FAIL: LINE could not reach the Dify endpoint (check the endpoint is enabled in Dify)")
                    return 1
                print("DONE (line-webhook)")
                return 0

            say(f"LINE: looking for the Official Account named {cfg['name']!r}")
            base = find_oa(page, cfg["name"])
            snap(page, "line-oa-manager-accounts")
            if not base:
                if not cfg["email"]:
                    cfg["email"] = google_email(page)
                    if not cfg["email"]:
                        print("FAIL: LINE_OA_EMAIL is empty and no Google account is signed in to the project Chrome")
                        return 2
                    update_env(SETUP_ENV, {"LINE_OA_EMAIL": cfg["email"]})
                    say("  LINE_OA_EMAIL was empty: using the first Gmail account of the Chrome profile (saved to .setup.env)")
                say(f"LINE: no account named {cfg['name']!r}: creating it (once)")
                create_oa(page, cfg, snap)
                for _ in range(10):
                    base = find_oa(page, cfg["name"])
                    if base:
                        break
                    time.sleep(6)
                if not base:
                    snap(page, "line-oa-not-found-after-create")
                    print("FAIL: the new LINE Official Account does not show in the OA Manager yet")
                    return 1
                snap(page, "line-oa-created")
            say("LINE: account found; Messaging API")
            enable_messaging_api(page, base, cfg["company"], snap)
            text = body(page)
            channel_id, secret = find_channel_id(text), find_secret(text)
            snap(page, "line-oa-messaging-api-on", mask=True)
            if not (channel_id and secret):
                print("FAIL: could not read the Channel ID / Channel secret from the Messaging API page")
                return 1
            token = issue_token(page, channel_id, snap)
            if not token:
                print("FAIL: could not issue / read the channel access token")
                return 1
            update_env(SETUP_ENV, {"LINE_CHANNEL_ID": channel_id, "LINE_CHANNEL_SECRET": secret,
                                  "LINE_CHANNEL_ACCESS_TOKEN": token})
            say("LINE: Channel ID, Channel secret and access token saved to .setup.env (values hidden)")
            response_settings(page, base, snap)
            print("DONE (line)")
            return 0
        except Exception as e:
            print(f"FAIL: {e}")
            snap(page, "line-failed", mask=True)
            return 1
        finally:
            close_chrome(ctx)


if __name__ == "__main__":
    sys.exit(main())
