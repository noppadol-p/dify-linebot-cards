"""
一鍵設定 Webhook 端點：GET /setup 顯示表單、POST /setup 執行設定。

使用者在 Dify 填好 Channel Secret / Access Token 後，用瀏覽器開啟本端點：
  1. GET：預先算好本外掛的 Webhook URL（取自 Dify-Hook-Url，退回 Host 標頭），顯示確認表單
  2. POST：核對使用者輸入的 Channel Secret → 呼叫 LINE API 設定 Webhook URL → 請 LINE 送測試事件
     → 顯示結果（含 LINE 上「Use webhook」是否已開啟）

安全性：請求標頭可能被偽造（例如把 Host 改成攻擊者網域，藉此把客戶訊息導走），
所以一定要先輸入正確的 Channel Secret 才會動到 LINE 的設定；Secret 走 POST 內容，不放在網址。
"""
import hmac
import html
import logging
from typing import Mapping, Optional

from werkzeug import Request, Response
from dify_plugin import Endpoint

from core.constants import SETUP_PATH
from core.line_client import LineClient

logger = logging.getLogger(__name__)


def derive_webhook_url(request: Request) -> str:
    """推算本外掛 webhook（POST /）的公開網址；推算不出來時回傳空字串讓使用者自行填寫。"""
    hook = (request.headers.get("Dify-Hook-Url") or "").strip().split("?", 1)[0].rstrip("/")
    if hook:
        if hook.endswith(SETUP_PATH):
            hook = hook[: -len(SETUP_PATH)]
        return hook.rstrip("/") + "/"
    host = (request.headers.get("Host") or "").strip()
    return f"https://{host}/" if host else ""


def _page(body: str, status: int = 200) -> Response:
    doc = (
        "<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width,initial-scale=1'>"
        "<title>LINE Webhook Setup</title><style>"
        "body{font-family:system-ui,sans-serif;max-width:640px;margin:40px auto;padding:0 16px;color:#14213D}"
        "input{width:100%;padding:10px;font-size:16px;box-sizing:border-box;margin:6px 0 16px}"
        "button{background:#06C755;color:#fff;border:0;padding:12px 24px;font-size:16px;border-radius:8px;cursor:pointer}"
        ".ok{color:#047A34}.bad{color:#B42318}.note{color:#4A5568;font-size:14px}"
        "</style></head><body>" + body + "</body></html>"
    )
    return Response(status=status, response=doc, content_type="text/html; charset=utf-8",
                    headers={"Cache-Control": "no-store", "X-Frame-Options": "DENY"})


def _form(webhook_url: str, error: str = "", status: int = 200) -> Response:
    err = f"<p class='bad'>{html.escape(error)}</p>" if error else ""
    return _page(
        "<h1>LINE Webhook Setup</h1>"
        "<p>Sets this plugin as the Webhook URL of your LINE Official Account and tests the connection.</p>"
        f"{err}<form method='post'>"
        "<label>Webhook URL</label>"
        f"<input name='webhook_url' value='{html.escape(webhook_url, quote=True)}' required>"
        "<label>Channel Secret (to confirm you own this channel)</label>"
        "<input name='channel_secret' type='password' autocomplete='off' required>"
        "<button type='submit'>Set webhook</button></form>"
        "<p class='note'>Check that the Webhook URL matches the POST URL shown for this endpoint in Dify.</p>",
        status,
    )


class SetupEndpoint(Endpoint):
    """用瀏覽器一鍵把 LINE 的 Webhook URL 設成本外掛。"""

    def _invoke(self, request: Request, values: Mapping, settings: Mapping) -> Response:
        secret = settings.get("channel_secret") or ""
        token = settings.get("channel_access_token") or ""
        if not (secret and token):
            return _page("<h1>LINE Webhook Setup</h1><p class='bad'>Fill in Channel Secret and "
                         "Channel Access Token in the Dify endpoint settings first.</p>", 400)
        if request.method != "POST":
            return _form(derive_webhook_url(request))
        return self._submit(request, secret, token)

    def _submit(self, request: Request, secret: str, token: str) -> Response:
        url = (request.form.get("webhook_url") or "").strip()
        given = request.form.get("channel_secret") or ""
        if not hmac.compare_digest(given.encode("utf-8"), secret.encode("utf-8")):
            logger.warning("Webhook setup rejected: wrong channel secret")
            return _form(url, "Channel Secret does not match the one saved in Dify.", 403)
        if not url.startswith("https://") or len(url) > 500:
            return _form(url, "Webhook URL must start with https://", 400)

        line = LineClient(token)
        ok, err = line.set_webhook(url)
        if not ok:
            return _form(url, f"LINE did not accept the Webhook URL. {err}", 502)
        info: Optional[dict] = line.get_webhook_info() or {}
        test: Optional[dict] = line.test_webhook(url) or {}

        rows = [f"<p class='ok'>&#10003; Webhook URL set to <b>{html.escape(url)}</b></p>"]
        if test.get("success"):
            rows.append("<p class='ok'>&#10003; LINE test message reached the plugin.</p>")
        else:
            detail = test.get("detail") or test.get("reason") or "no response"
            rows.append(f"<p class='bad'>&#10007; LINE test failed: {html.escape(str(detail))}</p>")
        if info.get("active"):
            rows.append("<p class='ok'>&#10003; “Use webhook” is on.</p>")
        else:
            rows.append("<p class='bad'>&#10007; “Use webhook” is off. Turn it on in "
                        "LINE Developers Console → Messaging API.</p>")
        rows.append("<p>Now add your LINE Official Account as a friend and send a message to try it.</p>")
        return _page("<h1>LINE Webhook Setup</h1>" + "".join(rows))
