import os
from pathlib import Path


def _load_setup_env(root: Path = Path(__file__).resolve().parent) -> None:
    """本機 remote debug：Host/Port/Key 由 scripts/fetch_debug_key.py 寫在 .setup.env（自動產生的值），
    SDK 只讀 .env，所以在匯入 SDK 前放進環境變數；.env 有值時以 .env 為準。打包後在 Dify 上沒有這個檔，什麼都不做。"""
    def read(path: Path) -> dict:
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except OSError:
            return {}
        pairs = (l.split("=", 1) for l in lines if "=" in l and not l.lstrip().startswith("#"))
        return {k.strip(): v.strip().strip('"').strip("'") for k, v in pairs}
    own = {k for k, v in read(root / ".env").items() if v}
    for k, v in read(root / ".setup.env").items():
        if v and k not in own:
            os.environ.setdefault(k, v)
    if os.name == "nt":     # Windows 上 gevent 預設的 DNS resolver 會讓外掛當掉
        os.environ.setdefault("GEVENT_RESOLVER", "block")


_load_setup_env()

from dify_plugin import Plugin, DifyPluginEnv  # noqa: E402
import logging  # noqa: E402
# INFO 等級可在 Dify 外掛日誌看到 LINE/Dify 呼叫失敗原因；除錯時可改 DEBUG
logging.basicConfig(level=logging.INFO)
# SDK 的 TCP reader 會把每個請求（含端點設定內的 channel secret/token）整包印在 INFO 日誌，
# 調高到 WARNING 避免秘密外洩到日誌檔；需要看原始事件時再暫時改回 INFO
logging.getLogger("dify_plugin.core.server.tcp.request_reader").setLevel(logging.WARNING)

plugin = Plugin(DifyPluginEnv(MAX_REQUEST_TIMEOUT=120))

if __name__ == '__main__':
    plugin.run()
