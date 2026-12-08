"""
Tests for scripts/build_difypkg.py: the package contains the files the plugin needs, excludes what .difyignore lists
(docs, scripts, tests, .env, .venv), and never includes any secret file.
"""
import zipfile

from scripts import build_difypkg as bd


def test_package_has_plugin_files_and_skips_ignored(tmp_path):
    out = bd.build(out_dir=tmp_path)
    names = set(zipfile.ZipFile(out).namelist())
    for need in ("manifest.yaml", "main.py", "requirements.txt", "endpoints/setup.py", "group/linebot.yaml"):
        assert need in names, need
    for name in names:
        assert not name.startswith(("docs/", "scripts/", "tests/", ".venv/", ".git/", "screenshot/")), name
        assert name not in (".env", ".env.example", "CLAUDE.md") and "__pycache__" not in name, name
    assert out.name == f"linebot_cards-{bd.version()}.difypkg"


def test_ignore_rules():
    pats = [("docs", True, False), ("*.py[cod]", False, False), ("site", False, True), ("a/b.txt", False, True)]
    assert bd.ignored("docs/x.md", False, pats)
    assert bd.ignored("core/__pycache__/x.pyc", False, pats)
    assert not bd.ignored("core/docs.py", False, pats)
    assert bd.ignored("site", True, pats) and not bd.ignored("core/site", True, pats)
    assert bd.ignored("a/b.txt", False, pats)
