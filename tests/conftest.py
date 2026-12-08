"""Shared pytest setup: add the project root to sys.path so tests can import the endpoints package."""
import os
import sys

# Project root (the parent of tests/)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


import pytest


@pytest.fixture(autouse=True)
def _keep_real_run_files(tmp_path, monkeypatch):
    """Tests must not write the real .setup.status.json or screenshot/setup/ (that would overwrite the running setup status)."""
    sys.path.insert(0, os.path.join(ROOT, "scripts"))
    import importlib
    for name in ("auto_setup", "scripts.auto_setup"):          # tests use two import paths, so patch both modules
        mod = importlib.import_module(name)
        monkeypatch.setattr(mod, "STATUS", tmp_path / ".setup.status.json")
        monkeypatch.setattr(mod, "SHOTS", tmp_path / "shots")
    for name in ("browser_util", "scripts.browser_util"):
        monkeypatch.setattr(importlib.import_module(name), "SHOTS", tmp_path / "shots")
    monkeypatch.delenv("SETUP_RUN", raising=False)
    monkeypatch.delenv("SETUP_TASK", raising=False)
