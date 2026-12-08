import os
from pathlib import Path


def _load_setup_env(root: Path = Path(__file__).resolve().parent) -> None:
    """Local remote debug: scripts/fetch_debug_key.py writes Host/Port/Key to .setup.env (generated values),
    but the SDK reads only .env, so put them into environment variables before importing the SDK; a value in .env wins. Once packaged there is no such file on Dify, so this does nothing."""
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
    if os.name == "nt":     # On Windows the default gevent DNS resolver crashes the plugin
        os.environ.setdefault("GEVENT_RESOLVER", "block")


_load_setup_env()

from dify_plugin import Plugin, DifyPluginEnv  # noqa: E402
import logging  # noqa: E402
# INFO level shows why LINE/Dify calls failed in the Dify plugin log; switch to DEBUG when debugging
logging.basicConfig(level=logging.INFO)
# The SDK's TCP reader prints every whole request (including the channel secret/token in the endpoint settings) at INFO level,
# so raise it to WARNING to keep secrets out of log files; switch back to INFO temporarily to see raw events
logging.getLogger("dify_plugin.core.server.tcp.request_reader").setLevel(logging.WARNING)

plugin = Plugin(DifyPluginEnv(MAX_REQUEST_TIMEOUT=120))

if __name__ == '__main__':
    plugin.run()
