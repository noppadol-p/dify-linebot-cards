"""
scripts/dify_setup.py 的測試（不連 Dify、不開瀏覽器）：Chatflow DSL、模型選擇、
Knowledge 設定、重置只刪自己建立的東西、密鑰不會出現在輸出。
"""
import yaml

from scripts import dify_setup as ds


def test_dsl_is_a_valid_chatflow():
    dsl = yaml.safe_load(ds.build_dsl("11111111-2222-3333-4444-555555555555", "google/gemma-4-31b-it:free"))
    assert dsl["kind"] == "app" and isinstance(dsl["version"], str)
    assert dsl["app"]["mode"] == "advanced-chat" and dsl["app"]["name"] == "Jong Stit (V1) LINE Bot"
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
    llms = {"z-ai/glm-5.3-flash": 128000, "google/gemma-4-31b-it:free": 262144}
    embeds = {"qwen/qwen3-embedding-8b": 32000, "nvidia/nemotron-3.5-embed-8b:free": 8192}
    assert ds.choose_models(True, llms, embeds) == ("z-ai/glm-5.3-flash", 128000, "qwen/qwen3-embedding-8b", 32000)
    assert ds.choose_models(False, llms, embeds)[0] == "google/gemma-4-31b-it:free"
    assert ds.choose_models(False, llms, embeds)[2] == "nvidia/nemotron-3.5-embed-8b:free"
    # 偏好清單都下架時，改用任何免費模型
    # 只用指定的模型：不在清單裡的模型（即使是免費的）絕不自動選用
    import pytest
    with pytest.raises(RuntimeError):
        ds.choose_models(False, {"x/y:free": 1000}, {"a/b:free": 10})
    with pytest.raises(RuntimeError):     # 有額度時也不會退回免費模型
        ds.choose_models(True, {"google/gemma-4-31b-it:free": 1}, embeds)


def test_knowledge_config_keeps_urls_and_splits_by_product():
    cfg = ds.knowledge_config(["f1", "f2"], "qwen/qwen3-embedding-8b")
    rules = {r["id"]: r["enabled"] for r in cfg["process_rule"]["rules"]["pre_processing_rules"]}
    assert rules["remove_urls_emails"] is False                 # 卡片需要商品連結與圖片
    assert cfg["process_rule"]["rules"]["segmentation"]["separator"] == "\n\n"
    assert cfg["data_source"]["info_list"]["file_info_list"]["file_ids"] == ["f1", "f2"]
    assert cfg["embedding_model_provider"] == ds.OR_PROVIDER and cfg["doc_language"] == "Thai"


def test_knowledge_files_are_the_ready_made_dify_files(tmp_path):
    # 不依賴本機已經建好的檔案（新 clone 的專案還沒有 docs/knowledge/dify/）
    assert ds.DIFY_FILES.parent.name == "knowledge" and ds.DIFY_FILES.name == "dify"
    for n in ("products-fleece.md", "recommended.md", "company-01-doc.md", "README.txt", ".checked"):
        (tmp_path / n).write_text("x", encoding="utf-8")
    files = ds.knowledge_files(tmp_path)
    assert all(f.suffix == ".md" for f in files)
    # 只上傳準備好的檔案：商品、推薦商品、公司文件；不上傳只有分類連結的清單
    names = {f.name for f in files}
    assert "recommended.md" in names and any(n.startswith("products-") for n in names)
    assert any(n.startswith("company-") for n in names)
    assert not names & {"applications.md", "fabric-types.md", "brands.md"}


def test_upload_only_checked_files(tmp_path):
    (tmp_path / "a.md").write_text("x\ny\n", encoding="utf-8")
    assert not ds.knowledge_checked(tmp_path)                        # never checked
    (tmp_path / ds.CHECKED).write_text(ds.files_fingerprint(ds.knowledge_files(tmp_path)), encoding="utf-8")
    assert ds.knowledge_checked(tmp_path)
    (tmp_path / "a.md").write_text("x\nchanged\n", encoding="utf-8")  # changed after the check
    assert not ds.knowledge_checked(tmp_path)
    assert ds.chunk_tokens("company-01-doc.md") < ds.chunk_tokens("products-fleece.md")


N = ds.names(ds.DEFAULT_DISPLAY_NAME)


def test_display_name_default_and_from_env(tmp_path):
    assert ds.display_name(tmp_path / "missing.env") == "Jong Stit (V1)"
    env = tmp_path / ".env"
    env.write_text("INSTALL_METHOD=remote\nDISPLAY_NAME=ร้านผ้าดี\n", encoding="utf-8")
    assert ds.display_name(env) == "ร้านผ้าดี"
    assert ds.names("ร้านผ้าดี")["app"] == "ร้านผ้าดี LINE Bot"
    assert all(len(v) <= 40 for v in ds.names("x" * 60).values())


def test_env_example_has_display_name():
    assert ds.read_env(ds.ROOT / ".env.example").get("LINE_DISPLAY_NAME") == "Jong Stit (V1)"


class FakeCon:
    def __init__(self):
        self.calls = []

    def get(self, path, params=None, **kw):
        if path == "/apps":
            return {"data": [{"id": "a1", "name": N["app"]}, {"id": "a2", "name": N["app"] + " copy"}, {"id": "a3", "name": "Other team app"}]}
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
    # reset 刪掉所有以店名開頭的舊 App（含複本），別人的 App 不動
    assert ("DELETE", "/apps/a1", None) in con.calls and ("DELETE", "/apps/a2", None) in con.calls
    assert ("DELETE", "/apps/a3", None) not in con.calls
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
    monkeypatch.setattr(ds, "ENV_FILE", tmp_path / ".env")      # never the real .env (it holds real LINE values)
    assert ds.main(["--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "sk-or-secret-123" not in out and "abc\n" not in out
    assert "OPENROUTER_API_KEY: set (hidden)" in out and "LINE_CHANNEL_ACCESS_TOKEN: MISSING" in out


def test_setup_files_are_git_ignored():
    text = (ds.ROOT / ".gitignore").read_text(encoding="utf-8")
    assert ".setup.env" in text and ".setup.state.json" in text


def test_missing_openrouter_key_stops_before_dify(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(ds, "SETUP_ENV", tmp_path / "none.env")
    monkeypatch.setattr(ds, "ENV_FILE", tmp_path / "none2.env")
    assert ds.main([]) == 2                      # 不會開瀏覽器、不會動到 Dify
    assert "OPENROUTER_API_KEY is missing" in capsys.readouterr().out


def test_busy_free_model_falls_back_to_the_next(monkeypatch):
    # 免費模型上游 429 時換下一個模型，不要整個任務失敗
    monkeypatch.setattr(ds.time, "sleep", lambda s: None)

    class Con:
        def __init__(self):
            self.tried = []

        def post(self, path, body=None, **kw):
            self.tried.append(body["model"])
            if body["model"] == "a:free":
                raise RuntimeError("HTTP 400: Credentials validation failed with status code 429 ... rate-limited upstream")
            return {}

    setup = ds.Setup(Con(), {}, resume=False)
    got = setup.add_model("/b", "llm", ["a:free", "b:free"], {"a:free": 1000, "b:free": 2000}, lambda m, c: {})
    assert got == "b:free" and setup.con.tried == ["a:free", "b:free"]
    assert ds.model_candidates(["x", "a:free"], {"a:free": 1, "z:free": 9, "p": 5}) == ["a:free"]
    assert not ds.is_busy(RuntimeError("HTTP 400: invalid api key"))


def test_knowledge_rate_limit_waits_and_retries(monkeypatch):
    # Dify 免費方案知識庫有每分鐘請求上限：等一下再試，不要整個任務失敗
    monkeypatch.setattr(ds.time, "sleep", lambda s: None)
    calls = []

    def do():
        calls.append(1)
        if len(calls) < 3:
            raise RuntimeError("HTTP 403: Sorry, you have reached the knowledge base request rate limit of your subscription.")
        return {"ok": 1}

    assert ds.Setup(None, {}, resume=False).kb_call(do) == {"ok": 1} and len(calls) == 3


def test_console_waits_on_plan_rate_limit():
    # Dify 方案請求上限（403 "rate limit"）：所有 console 呼叫都會等一下再試
    from scripts import dify_console as dc

    class Resp:
        def __init__(self, status, text):
            self.status, self._t = status, text

        def text(self):
            return self._t

    answers = [Resp(403, '{"message": "you have reached the knowledge base request rate limit"}'), Resp(200, '{"a": 1}')]

    class Ctx:
        class request:
            @staticmethod
            def fetch(url, **kw):
                return answers.pop(0)

        def cookies(self):
            return []

    slept = []
    con = dc.Console(Ctx(), "https://x/console/api", sleep=slept.append)
    assert con.get("/datasets") == {"a": 1} and slept == [60]


def test_own_openrouter_key_in_env_wins(tmp_path):
    # 使用者在 .env 填自己的 OpenRouter 金鑰（有額度）時，優先使用
    setup_env, env = tmp_path / ".setup.env", tmp_path / ".env"
    setup_env.write_text("OPENROUTER_API_KEY=from-setup\nLINE_CHANNEL_SECRET=s\n", encoding="utf-8")
    env.write_text("OPENROUTER_API_KEY=\n", encoding="utf-8")
    assert ds.load_secrets(setup_env, env)["OPENROUTER_API_KEY"] == "from-setup"
    env.write_text("OPENROUTER_API_KEY=own\n", encoding="utf-8")
    got = ds.load_secrets(setup_env, env)
    assert got["OPENROUTER_API_KEY"] == "own" and got["LINE_CHANNEL_SECRET"] == "s"
    assert "OPENROUTER_API_KEY=" in (ds.ROOT / ".env.example").read_text(encoding="utf-8")


def test_model_lists_come_from_env_and_example_matches_defaults(tmp_path):
    # 模型清單寫在 .env；.env.example 與程式預設值一致
    env = tmp_path / ".env"
    env.write_text("OPENROUTER_LLM_MODEL=a/b\nOPENROUTER_FREE_EMBEDDING_MODELS=x:free, y:free\n", encoding="utf-8")
    got = ds.model_lists(env)
    assert got["PAID_LLM"] == ["a/b"] and got["FREE_EMBED"] == ["x:free", "y:free"]
    assert got["PAID_EMBED"] == ds.PAID_EMBED
    example = ds.model_lists(ds.ROOT / ".env.example")
    assert example == {"PAID_LLM": ds.PAID_LLM, "PAID_EMBED": ds.PAID_EMBED,
                       "FREE_LLM": ds.FREE_LLM, "FREE_EMBED": ds.FREE_EMBED}
    text = (ds.ROOT / ".env.example").read_text(encoding="utf-8")
    assert all(f"{v}=" in text for v in ds.MODEL_VARS)


def test_credential_ids_found_by_name():
    data = {"current_credential_id": "c1", "available_credentials": [
        {"credential_id": "c1", "credential_name": "linebot-cards"}, {"credential_id": "c2", "credential_name": "mine"}]}
    assert ds._credential_ids(data, "linebot-cards") == ["c1"]


def test_reset_deletes_all_knowledge_named_after_the_shop():
    # 舊版本留下的 "Jong Stit สินค้า" 等知識庫也要刪掉（佔向量空間）；別人的知識庫不動
    deleted = []

    class Con:
        def get(self, path, **kw):
            return {"data": [{"id": "1", "name": "Jong Stit สินค้า"}, {"id": "2", "name": "Jong Stit เอกสาร"},
                             {"id": "3", "name": "Other team KB"}, {"id": "4", "name": "Jong Stitch"}]}

        def delete(self, path, **kw):
            deleted.append(path)

    ds.Setup(Con(), {}, resume=False, previous={"display_name": "Jong Stit"}).delete_knowledge()
    assert deleted == ["/datasets/1", "/datasets/2"]


def test_vector_space_error_waits_then_retries_once(monkeypatch):
    # 向量空間預約（30 分鐘）還沒釋放：刪掉自己的知識庫、等待（顯示剩餘時間）、再試一次
    monkeypatch.setattr(ds, "VECTOR_WAIT", 120)
    monkeypatch.setattr(ds.time, "sleep", lambda s: None)
    setup = ds.Setup(None, {}, resume=False)
    setup.state["embedding"] = "qwen/qwen3-embedding-8b"
    tries, deleted = [], []
    setup.delete_knowledge = lambda: deleted.append(1)

    def knowledge(emb):
        tries.append(emb)
        if len(tries) == 1:
            raise RuntimeError("indexing failed: Vector storage is estimated to reach 70 MB after this upload, "
                               "exceeding the 50 MB limit of the current plan.")
        return "ds1"

    setup.setup_knowledge = knowledge
    setup.run_task("knowledge", alone=True)
    assert len(tries) == 2 and len(deleted) == 2       # redo cleanup + cleanup before the wait
    assert ds.knowledge_config(["f"], "m")["process_rule"]["rules"]["segmentation"]["max_tokens"] == ds.CHUNK_TOKENS


def test_line_values_can_be_overridden_in_env(tmp_path):
    # 頻道名稱是使用者在 .env 設定的；Secret/Token/Webhook 由 setup 寫進 .setup.env，但使用者在 .env 填的值優先
    env = tmp_path / ".env"
    env.write_text("LINE_DISPLAY_NAME=Shop A\nLINE_CHANNEL_NAME=\nLINE_CHANNEL_SECRET=s1\nLINE_CHANNEL_ACCESS_TOKEN=t1\n",
                   encoding="utf-8")
    got = ds.load_secrets(tmp_path / "none", env)
    assert got["LINE_CHANNEL_SECRET"] == "s1" and got["LINE_CHANNEL_ACCESS_TOKEN"] == "t1"
    assert ds.line_channel_name(env) == "Shop A"
    env.write_text("LINE_DISPLAY_NAME=Shop A\nLINE_CHANNEL_NAME=Shop A Bot\n", encoding="utf-8")
    assert ds.line_channel_name(env) == "Shop A Bot"
    example = (ds.ROOT / ".env.example").read_text(encoding="utf-8")
    for var in ("LINE_DISPLAY_NAME=", "LINE_CHANNEL_NAME="):
        assert var in example, var


def test_generated_values_live_in_setup_env_and_user_values_win(tmp_path):
    (tmp_path / ".setup.env").write_text("LINE_CHANNEL_SECRET=made\nLINE_WEBHOOK_URL=https://w/\nOPENROUTER_API_KEY=gen\n",
                                         encoding="utf-8")
    (tmp_path / ".env").write_text("LINE_DISPLAY_NAME=Shop\nOPENROUTER_API_KEY=own\nLINE_CHANNEL_SECRET=\n",
                                   encoding="utf-8")
    s = ds.read_settings(tmp_path / ".env")
    assert s["LINE_CHANNEL_SECRET"] == "made" and s["LINE_WEBHOOK_URL"] == "https://w/"
    assert s["OPENROUTER_API_KEY"] == "own" and s["LINE_DISPLAY_NAME"] == "Shop"
    assert set(ds.GENERATED_KEYS).isdisjoint(ds.read_env(ds.ROOT / ".env.example"))
