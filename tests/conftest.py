"""pytest 共用設定：把專案根目錄加入 sys.path，讓測試能匯入 endpoints 套件。"""
import os
import sys

# 專案根目錄（tests/ 的上一層）
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


import pytest


@pytest.fixture(autouse=True)
def _keep_real_run_files(tmp_path, monkeypatch):
    """測試不可寫入真正的 .setup.status.json 與 screenshot/setup/（會蓋掉正在執行的 setup 狀態）。"""
    sys.path.insert(0, os.path.join(ROOT, "scripts"))
    import importlib
    for name in ("auto_setup", "scripts.auto_setup"):          # 測試用兩種匯入路徑，兩個 module 都要改
        mod = importlib.import_module(name)
        monkeypatch.setattr(mod, "STATUS", tmp_path / ".setup.status.json")
        monkeypatch.setattr(mod, "SHOTS", tmp_path / "shots")
    for name in ("browser_util", "scripts.browser_util"):
        monkeypatch.setattr(importlib.import_module(name), "SHOTS", tmp_path / "shots")
    monkeypatch.delenv("SETUP_RUN", raising=False)
    monkeypatch.delenv("SETUP_TASK", raising=False)
