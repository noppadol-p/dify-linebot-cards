"""
Tests for scripts/dify_setup.py (no Dify connection, no browser): Chatflow DSL, model choice,
Knowledge settings, reset deletes only what we created, and secrets never appear in the output.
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
    # No end node (rejected when overwriting an advanced-chat app)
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
    # When all preferred models are delisted, fall back to any free model
    # Only use the listed models: a model not in the list (even a free one) is never picked automatically
    import pytest
    with pytest.raises(RuntimeError):
        ds.choose_models(False, {"x/y:free": 1000}, {"a/b:free": 10})
    with pytest.raises(RuntimeError):     # with credits it does not fall back to free models either
        ds.choose_models(True, {"google/gemma-4-31b-it:free": 1}, embeds)


def test_knowledge_config_keeps_urls_and_splits_by_product():
    cfg = ds.knowledge_config(["f1", "f2"], "qwen/qwen3-embedding-8b")
    rules = {r["id"]: r["enabled"] for r in cfg["process_rule"]["rules"]["pre_processing_rules"]}
    assert rules["remove_urls_emails"] is False                 # cards need product links and images
    assert cfg["process_rule"]["rules"]["segmentation"]["separator"] == "\n\n"
    assert cfg["data_source"]["info_list"]["file_info_list"]["file_ids"] == ["f1", "f2"]
    assert cfg["embedding_model_provider"] == ds.OR_PROVIDER and cfg["doc_language"] == "Thai"


def test_knowledge_files_are_the_ready_made_dify_files(tmp_path):
    # Do not depend on files already built locally (a fresh clone has no docs/knowledge/dify/ yet)
    assert ds.DIFY_FILES.parent.name == "knowledge" and ds.DIFY_FILES.name == "dify"
    for n in ("products-fleece.md", "recommended.md", "company-01-doc.md", "README.txt", ".checked"):
        (tmp_path / n).write_text("x", encoding="utf-8")
    files = ds.knowledge_files(tmp_path)
    assert all(f.suffix == ".md" for f in files)
    # Upload only the prepared files: products, recommended products, company documents; not the list of category links only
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
                                   "available_model_credentials": [{"credential_id": "mc1", "credential_name": ds.CRED_NAME}]},
                                  {"model": "m2", "model_type": "llm", "unadded_to_model_list": True,
                                   "available_model_credentials": [{"credential_id": "mc2", "credential_name": ds.CRED_NAME}]},
                                  {"model": "m3", "model_type": "llm", "unadded_to_model_list": True,
                                   "available_model_credentials": [{"credential_id": "mc3", "credential_name": "user-own"}]}]}}]}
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
    # reset deletes every old App whose name starts with the shop name (including copies); other people's Apps are untouched
    assert ("DELETE", "/apps/a1", None) in con.calls and ("DELETE", "/apps/a2", None) in con.calls
    assert ("DELETE", "/apps/a3", None) not in con.calls
    assert ("DELETE", "/datasets/d1", None) in con.calls and ("DELETE", "/datasets/d2", None) not in con.calls
    assert ("POST", "/workspaces/current/endpoints/delete", {"endpoint_id": "e1"}) in con.calls
    assert ("POST", "/workspaces/current/plugin/uninstall", {"plugin_installation_id": "p1"}) in con.calls
    base = f"/workspaces/current/model-providers/{ds.OR_PROVIDER}"
    deleted_creds = [b["credential_id"] for m, p, b in con.calls if p == f"{base}/credentials" and m == "DELETE"]
    assert deleted_creds == ["c1"]                                # the user's own keys are untouched
    assert ("DELETE", f"{base}/models", {"model": "m1", "model_type": "llm"}) in con.calls
    # the model's own credential is deleted too, or Dify keeps listing the model name
    model_creds = [b["credential_id"] for m, p, b in con.calls if p == f"{base}/models/credentials"]
    assert model_creds == ["mc1", "mc2"]                          # m3 belongs to the user


def test_unused_models_are_removed_after_setup():
    # models tried but not used stay as "unadded" entries with our credential; only those are removed
    con = FakeCon()
    assert ds.Setup(con, {}, resume=False).delete_unused_models() == 1
    base = f"/workspaces/current/model-providers/{ds.OR_PROVIDER}/models"
    assert con.calls == [("DELETE", f"{base}/credentials", {"model": "m2", "model_type": "llm", "credential_id": "mc2"})]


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
    assert ds.main([]) == 2                      # opens no browser and does not touch Dify
    assert "OPENROUTER_API_KEY is missing" in capsys.readouterr().out


def test_busy_free_model_falls_back_to_the_next(monkeypatch):
    # When a free model gets an upstream 429, switch to the next model instead of failing the whole task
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
    # Dify free-plan knowledge has a per-minute request limit: wait and retry instead of failing the whole task
    monkeypatch.setattr(ds.time, "sleep", lambda s: None)
    calls = []

    def do():
        calls.append(1)
        if len(calls) < 3:
            raise RuntimeError("HTTP 403: Sorry, you have reached the knowledge base request rate limit of your subscription.")
        return {"ok": 1}

    assert ds.Setup(None, {}, resume=False).kb_call(do) == {"ok": 1} and len(calls) == 3


def test_console_waits_on_plan_rate_limit():
    # Dify plan request limit (403 "rate limit"): every console call waits and retries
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
    # When the user puts their own OpenRouter key (with credits) in .env, it is used first
    setup_env, env = tmp_path / ".setup.env", tmp_path / ".env"
    setup_env.write_text("OPENROUTER_API_KEY=from-setup\nLINE_CHANNEL_SECRET=s\n", encoding="utf-8")
    env.write_text("OPENROUTER_API_KEY=\n", encoding="utf-8")
    assert ds.load_secrets(setup_env, env)["OPENROUTER_API_KEY"] == "from-setup"
    env.write_text("OPENROUTER_API_KEY=own\n", encoding="utf-8")
    got = ds.load_secrets(setup_env, env)
    assert got["OPENROUTER_API_KEY"] == "own" and got["LINE_CHANNEL_SECRET"] == "s"
    assert "OPENROUTER_API_KEY=" in (ds.ROOT / ".env.example").read_text(encoding="utf-8")


def test_model_lists_come_from_env_and_example_matches_defaults(tmp_path):
    # The model lists are in .env; .env.example matches the code defaults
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
    # Knowledge bases left by older versions, such as "Jong Stit สินค้า", are deleted too (they use vector space); other people's knowledge bases are untouched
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
    # Vector space reservation (30 minutes) not released yet: delete our own knowledge base, wait (showing the time left), then try once more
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
    # The channel name is set by the user in .env; Secret/Token/Webhook are written to .setup.env by setup, but values the user put in .env win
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


def test_reset_always_reports_what_it_deleted(capsys):
    # reset always reports how many it deleted (including 0), so the manual and the user can see it really checked
    class Con:
        def get(self, path, **kw):
            return {"data": []}

    setup = ds.Setup(Con(), {}, resume=False)
    setup.plugin = lambda pid: None
    setup.reset()
    out = capsys.readouterr().out
    assert "reset: deleted apps=0, knowledge=0, plugin=0, endpoints=0, credentials=0 (nothing old was found)" in out


def test_result_pictures_open_the_right_page_and_wait_for_it():
    # Pictures for the manual: each task opens the page that shows its result and waits until it is
    # drawn (the 2026-12-08 run took them while Dify still showed grey placeholder boxes)
    pages = ds.RESULT_PAGES
    assert set(pages) == {"reset", "models", "knowledge", "app", "plugin", "endpoint"}
    assert pages["app"][1] == ".react-flow__node" and pages["knowledge"][1] == "table tbody tr"
    assert pages["endpoint"][0] == "/integrations/extension" and pages["endpoint"][2] == "plugin-card"
    url = ds.result_url("https://cloud.dify.ai/", "app", {"app_id": "A1"})
    assert url == "https://cloud.dify.ai/app/A1/workflow"
    assert ds.result_url("https://cloud.dify.ai", "knowledge", {}) is None      # id not known yet


def test_wait_ready_waits_for_the_placeholders_to_go(monkeypatch):
    from scripts import browser_util as bu
    monkeypatch.setattr(bu.time, "sleep", lambda s: None)
    counts = {"boxes": 3}

    class Loc:
        def __init__(self, sel):
            self.sel = sel

        def count(self):
            if self.sel == bu.LOADING:
                counts["boxes"] = max(0, counts["boxes"] - 1)
                return counts["boxes"]
            return 1

    class Page:
        def wait_for_load_state(self, *a, **k):
            pass

        def locator(self, sel):
            return Loc(sel)

    assert bu.wait_ready(Page(), ".react-flow__node", timeout=5) is True
    assert counts["boxes"] == 0
