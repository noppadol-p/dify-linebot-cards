"""
scripts/dify_setup.py 的測試（不連 Dify、不開瀏覽器）：Chatflow DSL、模型選擇、
Knowledge 設定、重置只刪自己建立的東西、密鑰不會出現在輸出。
"""
import yaml

from scripts import dify_setup as ds


def test_dsl_is_a_valid_chatflow():
    dsl = yaml.safe_load(ds.build_dsl("11111111-2222-3333-4444-555555555555", "google/gemma-4-31b-it:free"))
    assert dsl["kind"] == "app" and isinstance(dsl["version"], str)
    assert dsl["app"]["mode"] == "advanced-chat" and dsl["app"]["name"] == "Jong Stit LINE Bot"
    nodes = {n["id"]: n["data"] for n in dsl["workflow"]["graph"]["nodes"]}
    assert [n["data"]["type"] for n in dsl["workflow"]["graph"]["nodes"]] == ["start", "knowledge-retrieval", "llm", "answer"]
    assert {v["variable"] for v in nodes["start"]["variables"]} == {"displayName", "img"}
    assert nodes["knowledge"]["dataset_ids"] == ["11111111-2222-3333-4444-555555555555"]
    assert nodes["llm"]["model"] == {"provider": ds.OR_PROVIDER, "name": "google/gemma-4-31b-it:free", "mode": "chat",
                                     "completion_params": {"temperature": 0.3}}
    assert nodes["llm"]["context"]["variable_selector"] == ["knowledge", "result"]
    edges = [(e["source"], e["target"]) for e in dsl["workflow"]["graph"]["edges"]]
    assert edges == [("start", "knowledge"), ("knowledge", "llm"), ("llm", "answer")]
    # 沒有 end 節點（advanced-chat 覆寫時會被拒）
    assert "end" not in [n["data"]["type"] for n in dsl["workflow"]["graph"]["nodes"]]


def test_system_prompt_keeps_context_cards_and_adds_customer_name():
    sp = ds.system_prompt("Jong Stit")
    assert sp.startswith("คุณคือผู้ช่วยฝ่ายขายของ Jong Stit")
    assert "{{#context#}}" in sp and "```cards" in sp and "{{#start.displayName#}}" in sp
    assert sp.rstrip().endswith("ห้ามเขียนอะไรต่อหลังบล็อก cards")


def test_key_credits():
    assert not ds.key_has_credits({"data": {"is_free_tier": True, "limit_remaining": None}})
    assert ds.key_has_credits({"data": {"is_free_tier": False, "limit_remaining": None}})
    assert not ds.key_has_credits({"data": {"is_free_tier": False, "limit_remaining": 0}})


def test_choose_models_paid_and_free():
    llms = {"deepseek/deepseek-v4.1-flash": 128000, "google/gemma-4-31b-it:free": 262144}
    embeds = {"qwen/qwen3-embedding-8b": 32000, "nvidia/nemotron-3.5-embed-8b:free": 8192}
    assert ds.choose_models(True, llms, embeds) == ("deepseek/deepseek-v4.1-flash", 128000, "qwen/qwen3-embedding-8b", 32000)
    assert ds.choose_models(False, llms, embeds)[0] == "google/gemma-4-31b-it:free"
    assert ds.choose_models(False, llms, embeds)[2] == "nvidia/nemotron-3.5-embed-8b:free"
    # 偏好清單都下架時，改用任何免費模型
    assert ds.choose_models(False, {"x/y:free": 1000}, {"a/b:free": 10})[0::2] == ("x/y:free", "a/b:free")


def test_knowledge_config_keeps_urls_and_splits_by_product():
    cfg = ds.knowledge_config(["f1", "f2"], "qwen/qwen3-embedding-8b")
    rules = {r["id"]: r["enabled"] for r in cfg["process_rule"]["rules"]["pre_processing_rules"]}
    assert rules["remove_urls_emails"] is False                 # 卡片需要商品連結與圖片
    assert cfg["process_rule"]["rules"]["segmentation"]["separator"] == "\n\n"
    assert cfg["data_source"]["info_list"]["file_info_list"]["file_ids"] == ["f1", "f2"]
    assert cfg["embedding_model_provider"] == ds.OR_PROVIDER and cfg["doc_language"] == "Thai"


def test_knowledge_files_are_markdown_without_readme():
    files = ds.knowledge_files()
    assert files and all(f.suffix == ".md" and f.name != "README.md" for f in files)
    assert {f.parent.name for f in files} == {"products", "categories", "company"}


N = ds.names("Jong Stit")


def test_display_name_default_and_from_env(tmp_path):
    assert ds.display_name(tmp_path / "missing.env") == "Jong Stit"
    env = tmp_path / ".env"
    env.write_text("INSTALL_METHOD=remote\nDISPLAY_NAME=ร้านผ้าดี\n", encoding="utf-8")
    assert ds.display_name(env) == "ร้านผ้าดี"
    assert ds.names("ร้านผ้าดี")["app"] == "ร้านผ้าดี LINE Bot"
    assert all(len(v) <= 40 for v in ds.names("x" * 60).values())


def test_env_example_has_display_name():
    assert ds.read_env(ds.ROOT / ".env.example").get("DISPLAY_NAME") == "Jong Stit"


class FakeCon:
    def __init__(self):
        self.calls = []

    def get(self, path, params=None, **kw):
        if path == "/apps":
            return {"data": [{"id": "a1", "name": N["app"]}, {"id": "a2", "name": N["app"] + " copy"}]}
        if path == "/datasets":
            return {"data": [{"id": "d1", "name": N["kb"]}, {"id": "d2", "name": "other"}]}
        if path == "/workspaces/current/plugin/list":
            return {"plugins": [{"id": "p1", "plugin_id": ds.PLUGIN_ID}, {"id": "p2", "plugin_id": "x/other"}]}
        if path.startswith("/workspaces/current/endpoints/list"):
            return {"endpoints": [{"id": "e1"}]}
        if path == "/workspaces/current/model-providers":
            return {"data": [{"provider": ds.OR_PROVIDER, "custom_configuration": {
                "available_credentials": [{"credential_id": "c1", "credential_name": ds.CRED_NAME},
                                          {"credential_id": "c2", "credential_name": "user-own"}],
                "custom_models": [{"model": "m1", "model_type": "llm",
                                   "available_model_credentials": [{"credential_name": ds.CRED_NAME}]}]}}]}
        return {}

    def post(self, path, body=None, **kw):
        self.calls.append(("POST", path, body))
        return {}

    def delete(self, path, body=None, **kw):
        self.calls.append(("DELETE", path, body))
        return {}


def test_reset_deletes_only_what_setup_made():
    con = FakeCon()
    ds.Setup(con, {}, resume=False).reset()
    assert ("DELETE", "/apps/a1", None) in con.calls and ("DELETE", "/apps/a2", None) not in con.calls
    assert ("DELETE", "/datasets/d1", None) in con.calls and ("DELETE", "/datasets/d2", None) not in con.calls
    assert ("POST", "/workspaces/current/endpoints/delete", {"endpoint_id": "e1"}) in con.calls
    assert ("POST", "/workspaces/current/plugin/uninstall", {"plugin_installation_id": "p1"}) in con.calls
    deleted_creds = [b["credential_id"] for m, p, b in con.calls if p.endswith("/credentials") and m == "DELETE"]
    assert deleted_creds == ["c1"]                                # 使用者自己的金鑰不動
    assert ("DELETE", f"/workspaces/current/model-providers/{ds.OR_PROVIDER}/models",
            {"model": "m1", "model_type": "llm"}) in con.calls


def test_resume_deletes_nothing():
    con = FakeCon()
    ds.Setup(con, {}, resume=True).reset()
    assert con.calls == []


def test_dry_run_never_prints_secrets(tmp_path, monkeypatch, capsys):
    env = tmp_path / ".setup.env"
    env.write_text("OPENROUTER_API_KEY=sk-or-secret-123\nLINE_CHANNEL_SECRET=abc\n", encoding="utf-8")
    monkeypatch.setattr(ds, "SETUP_ENV", env)
    assert ds.main(["--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "sk-or-secret-123" not in out and "abc\n" not in out
    assert "OPENROUTER_API_KEY: set (hidden)" in out and "LINE_CHANNEL_ACCESS_TOKEN: MISSING" in out


def test_setup_files_are_git_ignored():
    text = (ds.ROOT / ".gitignore").read_text(encoding="utf-8")
    assert ".setup.env" in text and ".setup.state.json" in text


def test_missing_openrouter_key_stops_before_dify(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(ds, "SETUP_ENV", tmp_path / "none.env")
    assert ds.main([]) == 2                      # 不會開瀏覽器、不會動到 Dify
    assert "OPENROUTER_API_KEY is missing" in capsys.readouterr().out
