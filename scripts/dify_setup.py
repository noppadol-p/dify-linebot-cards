"""
Set up Dify for the LINE bot automatically, through the Dify console API.

    python scripts/dify_setup.py                         # Dify Cloud, full reset (default)
    python scripts/dify_setup.py --dify-url https://dify.example.com
    python scripts/dify_setup.py --resume                # keep what exists ("ทำต่อจากระบบเดิม")
    python scripts/dify_setup.py --dry-run               # show the plan only, change nothing

Steps
  1. Chrome opens Dify; the user signs in once (Google is fine). The login is kept.
  2. Reset: delete what an earlier run made (app, knowledge, endpoints, plugin,
     model credentials named "linebot-cards"), unless --resume.
  3. OpenRouter: install the model plugin, add the API key, pick the models
     (paid set if the key has credits, else free models), set them as defaults.
  4. Knowledge: upload docs/knowledge/jongstit/{products,categories,company}/*.md.
  5. Chatflow: import the app (Start -> Knowledge -> LLM -> Answer) and publish.
  6. Plugin: build dist/*.difypkg and install it (permanent install).
  7. Endpoint: create it with the LINE secrets and the app, then set the LINE webhook.

The shop / bot name is DISPLAY_NAME in .env (default "Jong Stit", see .env.example).
It names the app, knowledge and endpoint, and the bot introduces itself with it.

Secrets come from .setup.env (git-ignored): OPENROUTER_API_KEY, LINE_CHANNEL_SECRET,
LINE_CHANNEL_ACCESS_TOKEN. They go straight from that file to Dify / LINE and are
never printed. Non-secret ids of what was created are written to .setup.state.json.
"""
import argparse
import json
import sys
import time
import urllib.request
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT))

from prompt_docs import block_under, read  # noqa: E402

SETUP_ENV = ROOT / ".setup.env"
ENV_FILE = ROOT / ".env"
DEFAULT_DISPLAY_NAME = "Jong Stit"
STATE_FILE = ROOT / ".setup.state.json"
KNOWLEDGE = ROOT / "docs" / "knowledge" / "jongstit"
KNOWLEDGE_DIRS = ("products", "categories", "company")

CRED_NAME = "linebot-cards"
PLUGIN_ID = "nopame/linebot_cards"

OR_PLUGIN = "langgenius/openrouter"
OR_PROVIDER = "langgenius/openrouter/openrouter"
OR_API = "https://openrouter.ai/api/v1"
MARKETPLACE = "https://marketplace.dify.ai/api/v1"

# paid set = the models in the course deck; free set = used when the key has no credits
PAID_LLM = ["deepseek/deepseek-v4.1-flash"]
PAID_EMBED = ["qwen/qwen3-embedding-8b"]
FREE_LLM = ["google/gemma-4-31b-it:free", "nvidia/nemotron-3-ultra-550b-a55b:free",
            "google/gemma-4-26b-a4b-it:free", "openrouter/free"]
FREE_EMBED = ["nvidia/nemotron-3.5-embed-8b:free", "nvidia/nemotron-3.5-embed-1b:free"]

DSL_VERSION = "0.7.0"


def say(step: str, msg: str) -> None:
    print(f"[{step}] {msg}", flush=True)


# ── local files ──────────────────────────────────

def read_env(path: Path) -> Dict[str, str]:
    env: Dict[str, str] = {}
    if not path.exists():
        return env
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def display_name(env_file: Path = None) -> str:
    """Shop / bot name from .env (DISPLAY_NAME), else the default."""
    return (read_env(env_file or ENV_FILE).get("DISPLAY_NAME") or "").strip() or DEFAULT_DISPLAY_NAME


def names(shop: str) -> Dict[str, str]:
    """Names of what the setup creates; Dify limits dataset names to 40 characters."""
    return {"app": f"{shop} LINE Bot"[:40], "kb": f"{shop} สินค้าและข้อมูลบริษัท"[:40], "endpoint": f"LINE {shop}"[:40]}


def knowledge_files(root: Path = KNOWLEDGE) -> List[Path]:
    """The .md files to upload (README and CSV/JSON are not knowledge)."""
    return [p for d in KNOWLEDGE_DIRS for p in sorted((root / d).glob("*.md"))]


# ── OpenRouter: which models ─────────────────────

def _get_json(url: str, key: Optional[str] = None, timeout: int = 30):
    headers = {"User-Agent": "dify-linebot-cards-setup"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=timeout) as r:
        return json.load(r)


def key_has_credits(info: dict) -> bool:
    """OpenRouter /key: a key that never bought credits is 'free tier' (free models only)."""
    data = info.get("data", info) if isinstance(info, dict) else {}
    if data.get("is_free_tier", True):
        return False
    remaining = data.get("limit_remaining")
    return remaining is None or remaining > 0


def choose_models(paid: bool, llm_ids: Dict[str, int], embed_ids: Dict[str, int]) -> Tuple[str, int, str, int]:
    """Pick (llm, llm_context, embedding, embedding_context) that exist on OpenRouter right now."""
    def first(wanted, available, fallback_suffix):
        for m in wanted:
            if m in available:
                return m
        free = [m for m in available if m.endswith(fallback_suffix)]
        if free:
            return max(free, key=lambda m: available[m] or 0)
        raise RuntimeError(f"none of these models is available on OpenRouter: {', '.join(wanted)}")

    llm = first((PAID_LLM if paid else []) + FREE_LLM, llm_ids, ":free")
    emb = first((PAID_EMBED if paid else []) + FREE_EMBED, embed_ids, ":free")
    return llm, llm_ids.get(llm) or 32768, emb, embed_ids.get(emb) or 8192


def openrouter_models(key: str) -> Tuple[bool, Dict[str, int], Dict[str, int]]:
    paid = key_has_credits(_get_json(f"{OR_API}/key", key))
    llms = {m["id"]: m.get("context_length") or 0 for m in _get_json(f"{OR_API}/models")["data"]}
    embeds = {m["id"]: m.get("context_length") or 0 for m in _get_json(f"{OR_API}/embeddings/models")["data"]}
    return paid, llms, embeds


# ── Chatflow DSL ─────────────────────────────────

def system_prompt(shop: str = DEFAULT_DISPLAY_NAME) -> str:
    """The system prompt from docs/prompts/dify-llm-prompt.md with the shop name and the customer's LINE name."""
    sp = block_under(read("dify-llm-prompt.md"), "System prompt")
    sp = sp.replace("ผู้ช่วยฝ่ายขายของบริษัท", f"ผู้ช่วยฝ่ายขายของ {shop}", 1)
    return sp.replace("\n\nข้อมูลสินค้าที่ค้นได้:",
                      "\nลูกค้าชื่อ {{#start.displayName#}} (เรียกชื่อได้เมื่อเหมาะสม)\n\nข้อมูลสินค้าที่ค้นได้:", 1)


def build_dsl(dataset_id: str, llm_model: str, or_identifier: Optional[str] = None,
              shop: str = DEFAULT_DISPLAY_NAME) -> str:
    def node(nid, x, data):
        return {"id": nid, "type": "custom", "position": {"x": x, "y": 280},
                "sourcePosition": "right", "targetPosition": "left", "data": {"desc": "", "selected": False, **data}}

    def edge(src, src_type, tgt, tgt_type):
        return {"id": f"{src}-{tgt}", "source": src, "sourceHandle": "source", "target": tgt,
                "targetHandle": "target", "type": "custom",
                "data": {"sourceType": src_type, "targetType": tgt_type, "isInIteration": False}}

    start = node("start", 80, {"type": "start", "title": "Start", "variables": [
        {"variable": "displayName", "label": "ชื่อลูกค้า", "type": "text-input", "required": False,
         "max_length": 100, "options": []},
        {"variable": "img", "label": "รูปจากลูกค้า", "type": "file", "required": False,
         "allowed_file_types": ["image"], "allowed_file_extensions": [],
         "allowed_file_upload_methods": ["remote_url", "local_file"], "options": []},
    ]})
    knowledge = node("knowledge", 380, {
        "type": "knowledge-retrieval", "title": "ค้นข้อมูลสินค้า",
        "query_variable_selector": ["start", "sys.query"], "dataset_ids": [dataset_id],
        "retrieval_mode": "multiple",
        "multiple_retrieval_config": {"top_k": 6, "reranking_enable": False, "reranking_mode": "reranking_model"},
    })
    llm = node("llm", 680, {
        "type": "llm", "title": "ตอบลูกค้า", "variables": [],
        "model": {"provider": OR_PROVIDER, "name": llm_model, "mode": "chat",
                  "completion_params": {"temperature": 0.3}},
        "prompt_template": [{"role": "system", "text": system_prompt(shop)}],
        "context": {"enabled": True, "variable_selector": ["knowledge", "result"]},
        "memory": {"query_prompt_template": "{{#sys.query#}}", "role_prefix": {"user": "", "assistant": ""},
                   "window": {"enabled": True, "size": 10}},
        "vision": {"enabled": False},
    })
    answer = node("answer", 980, {"type": "answer", "title": "Answer", "answer": "{{#llm.text#}}", "variables": []})
    dsl = {
        "app": {"mode": "advanced-chat", "name": names(shop)["app"],
                "description": f"ผู้ช่วยฝ่ายขายของ {shop} ตอบทาง LINE พร้อมการ์ดสินค้า",
                "icon": "🧵", "icon_type": "emoji", "icon_background": "#E0F2FE", "use_icon_as_answer_icon": False},
        "kind": "app",
        "version": DSL_VERSION,
        "dependencies": ([{"type": "marketplace", "value": {"marketplace_plugin_unique_identifier": or_identifier}}]
                         if or_identifier else []),
        "workflow": {
            "conversation_variables": [], "environment_variables": [],
            "features": {"file_upload": {"enabled": False}, "opening_statement": "", "suggested_questions": [],
                         "retriever_resource": {"enabled": False},
                         "sensitive_word_avoidance": {"enabled": False}, "speech_to_text": {"enabled": False},
                         "suggested_questions_after_answer": {"enabled": False},
                         "text_to_speech": {"enabled": False, "language": "", "voice": ""}},
            "graph": {"nodes": [start, knowledge, llm, answer],
                      "edges": [edge("start", "start", "knowledge", "knowledge-retrieval"),
                                edge("knowledge", "knowledge-retrieval", "llm", "llm"),
                                edge("llm", "llm", "answer", "answer")]},
        },
    }
    return yaml.safe_dump(dsl, allow_unicode=True, sort_keys=False)


def knowledge_config(file_ids: List[str], embed_model: str) -> dict:
    """datasets/init body. Products are separated by blank lines, so each chunk is about one product.
    URLs must stay in the text (the bot copies product links and images into the cards)."""
    return {
        "data_source": {"type": "upload_file",
                        "info_list": {"data_source_type": "upload_file", "file_info_list": {"file_ids": file_ids}}},
        "indexing_technique": "high_quality",
        "process_rule": {"mode": "custom", "rules": {
            "pre_processing_rules": [{"id": "remove_extra_spaces", "enabled": True},
                                     {"id": "remove_urls_emails", "enabled": False}],
            "segmentation": {"separator": "\n\n", "max_tokens": 800, "chunk_overlap": 0}}},
        "doc_form": "text_model",
        "doc_language": "Thai",
        "retrieval_model": {"search_method": "hybrid_search", "reranking_enable": False,
                            "reranking_mode": "weighted_score", "top_k": 6, "score_threshold_enabled": False,
                            "weights": {"weight_type": "customized",
                                        "vector_setting": {"vector_weight": 0.6, "embedding_provider_name": OR_PROVIDER,
                                                           "embedding_model_name": embed_model},
                                        "keyword_setting": {"keyword_weight": 0.4}}},
        "embedding_model": embed_model,
        "embedding_model_provider": OR_PROVIDER,
    }


def endpoint_settings(secrets: Dict[str, str], app_id: str) -> dict:
    return {"channel_secret": secrets["LINE_CHANNEL_SECRET"],
            "channel_access_token": secrets["LINE_CHANNEL_ACCESS_TOKEN"],
            "app": {"app_id": app_id},
            "card_template": "carousel", "pass_display_name": True,
            "display_name_variable": "displayName", "img_variable_name": "img"}


# ── Dify steps ───────────────────────────────────

class Setup:
    def __init__(self, con, secrets: Dict[str, str], resume: bool, shop: str = DEFAULT_DISPLAY_NAME,
                 previous: Optional[dict] = None):
        self.con, self.secrets, self.resume, self.shop = con, secrets, resume, shop
        self.n = names(shop)
        self.previous = previous or {}     # last run's state: its names are reset too if DISPLAY_NAME changed
        self.state: Dict[str, object] = {"display_name": shop, "names": self.n}

    # helpers
    def wait_task(self, task_id: str, timeout: int = 600) -> None:
        deadline = time.time() + timeout
        while time.time() < deadline:
            task = self.con.get(f"/workspaces/current/plugin/tasks/{task_id}").get("task", {})
            status = task.get("status")
            if status == "success":
                return
            if status == "failed":
                msgs = "; ".join(p.get("message", "") for p in task.get("plugins", []) if p.get("message"))
                raise RuntimeError(f"plugin install failed: {msgs or task}")
            time.sleep(3)
        raise TimeoutError("plugin install did not finish in time")

    def installed(self) -> List[dict]:
        return self.con.get("/workspaces/current/plugin/list", params={"page": 1, "page_size": 256}).get("plugins", [])

    def plugin(self, plugin_id: str) -> Optional[dict]:
        return next((p for p in self.installed() if p.get("plugin_id") == plugin_id), None)

    # 1. account
    def check_account(self) -> None:
        summary = self.con.get("/workspaces/current/summary")
        role = summary.get("role")
        say("1/7", f"signed in, workspace \"{summary.get('name')}\" (role {role})")
        if role not in ("owner", "admin"):
            raise PermissionError("this setup needs the workspace owner or an admin account")

    # 2. reset
    def reset(self) -> None:
        if self.resume:
            say("2/7", "resume: keeping what exists (ทำต่อจากระบบเดิม)")
            return
        old_names = [self.n] + ([self.previous["names"]] if isinstance(self.previous.get("names"), dict) else [])
        for app_name in dict.fromkeys(n["app"] for n in old_names):
            for app in self.con.get("/apps", params={"page": 1, "limit": 100, "name": app_name}).get("data", []):
                if app.get("name") == app_name:
                    self.con.delete(f"/apps/{app['id']}")
                    say("2/7", f"deleted old app {app_name}")
        for kb_name in dict.fromkeys(n["kb"] for n in old_names):
            for ds in self.con.get("/datasets", params={"page": 1, "limit": 100, "keyword": kb_name}).get("data", []):
                if ds.get("name") == kb_name:
                    self.con.delete(f"/datasets/{ds['id']}")
                    say("2/7", f"deleted old knowledge {kb_name}")
        old = self.plugin(PLUGIN_ID)
        if old:
            eps = self.con.get("/workspaces/current/endpoints/list/plugin",
                               params={"plugin_id": PLUGIN_ID, "page": 1, "page_size": 100}).get("endpoints", [])
            for ep in eps:
                self.con.post("/workspaces/current/endpoints/delete", {"endpoint_id": ep["id"]})
            try:
                self.con.post("/workspaces/current/plugin/uninstall", {"plugin_installation_id": old["id"]})
                say("2/7", f"removed old plugin and {len(eps)} endpoint(s)")
            except Exception as e:  # a remote-debug plugin cannot be uninstalled
                say("2/7", f"old plugin kept ({e.__class__.__name__}); {len(eps)} endpoint(s) removed")
        self.delete_model_credentials()

    def delete_model_credentials(self) -> None:
        """Remove the credentials an earlier run added (only ours, by name)."""
        try:
            providers = self.con.get("/workspaces/current/model-providers").get("data", [])
        except Exception:
            return
        prov = next((p for p in providers if p.get("provider") == OR_PROVIDER), None)
        if not prov:
            return
        custom = prov.get("custom_configuration") or {}
        for cred in custom.get("available_credentials") or []:
            if cred.get("credential_name") == CRED_NAME:
                self.con.delete(f"/workspaces/current/model-providers/{OR_PROVIDER}/credentials",
                                body={"credential_id": cred["credential_id"]})
        for model in custom.get("custom_models") or []:
            names = [c.get("credential_name") for c in model.get("available_model_credentials") or []]
            if CRED_NAME in names:
                self.con.delete(f"/workspaces/current/model-providers/{OR_PROVIDER}/models",
                                body={"model": model["model"], "model_type": model["model_type"]})
        say("2/7", "removed old OpenRouter credentials named " + CRED_NAME)

    # 3. OpenRouter
    def setup_models(self) -> Tuple[str, str]:
        key = self.secrets.get("OPENROUTER_API_KEY", "")
        if not key:
            raise RuntimeError("OPENROUTER_API_KEY is missing in .setup.env (run the OpenRouter step first)")
        ident = _get_json(f"{MARKETPLACE}/plugins/{OR_PLUGIN}/versions?page=1&page_size=1")["data"]["versions"][0][
            "unique_identifier"]
        self.state["openrouter_plugin"] = ident
        if not self.plugin(OR_PLUGIN):
            res = self.con.post("/workspaces/current/plugin/install/marketplace", {"plugin_unique_identifiers": [ident]})
            if not res.get("all_installed"):
                self.wait_task(res["task_id"])
            say("3/7", "installed the OpenRouter model plugin")
        paid, llms, embeds = openrouter_models(key)
        llm, llm_ctx, emb, emb_ctx = choose_models(paid, llms, embeds)
        say("3/7", f"key has credits: {'yes' if paid else 'no (free models)'}; LLM {llm}; embedding {emb}")
        base = f"/workspaces/current/model-providers/{OR_PROVIDER}"
        try:
            self.con.post(f"{base}/credentials", {"credentials": {"api_key": key}, "name": CRED_NAME})
        except Exception as e:
            say("3/7", f"provider key not added ({str(e)[:120]}); custom model keys are used instead")
        self.con.post(f"{base}/models/credentials", {
            "model": llm, "model_type": "llm", "name": CRED_NAME,
            "credentials": {"api_key": key, "mode": "chat", "context_size": str(llm_ctx),
                            "max_tokens_to_sample": "4096", "vision_support": "no_support",
                            "function_calling_type": "no_call"}})
        self.con.post(f"{base}/models/credentials", {
            "model": emb, "model_type": "text-embedding", "name": CRED_NAME,
            "credentials": {"api_key": key, "context_size": str(emb_ctx)}})
        self.con.post("/workspaces/current/default-model", {"model_settings": [
            {"model_type": "llm", "provider": OR_PROVIDER, "model": llm},
            {"model_type": "text-embedding", "provider": OR_PROVIDER, "model": emb}]})
        self.state.update({"llm": llm, "embedding": emb, "paid_models": paid})
        say("3/7", "OpenRouter key and models are set (key hidden)")
        return llm, emb

    # 4. knowledge
    def setup_knowledge(self, emb: str) -> str:
        if self.resume:
            for ds in self.con.get("/datasets", params={"page": 1, "limit": 100, "keyword": self.n["kb"]}).get("data", []):
                if ds.get("name") == self.n["kb"]:
                    say("4/7", "resume: using the existing knowledge")
                    return ds["id"]
        files = knowledge_files()
        if not files:
            raise RuntimeError("no knowledge files; run scripts/crawl_jongstit.py first")
        ids = []
        for f in files:
            res = self.con.upload("/files/upload", "file", f.name, f.read_bytes(), "text/markdown",
                                  params={"source": "datasets"})
            ids.append(res["id"])
        say("4/7", f"uploaded {len(ids)} files")
        res = self.con.post("/datasets/init", knowledge_config(ids, emb))
        ds_id, batch = res["dataset"]["id"], res["batch"]
        self.con.patch(f"/datasets/{ds_id}", {"name": self.n["kb"]})
        self.wait_indexing(ds_id, batch)
        self.state["dataset_id"] = ds_id
        return ds_id

    def wait_indexing(self, ds_id: str, batch: str, timeout: int = 1800) -> None:
        deadline, last = time.time() + timeout, ""
        while time.time() < deadline:
            docs = self.con.get(f"/datasets/{ds_id}/batch/{batch}/indexing-status").get("data", [])
            done = [d for d in docs if d.get("indexing_status") in ("completed", "error")]
            errors = [d for d in docs if d.get("indexing_status") == "error"]
            line = f"indexing {len(done)}/{len(docs)} files"
            if line != last:
                say("4/7", line)
                last = line
            if docs and len(done) == len(docs):
                if errors:
                    raise RuntimeError("indexing failed: " + "; ".join(str(d.get("error"))[:120] for d in errors))
                return
            time.sleep(5)
        raise TimeoutError("knowledge indexing did not finish in time")

    # 5. app
    def setup_app(self, ds_id: str, llm: str) -> str:
        if self.resume:
            for app in self.con.get("/apps", params={"page": 1, "limit": 100, "name": self.n["app"]}).get("data", []):
                if app.get("name") == self.n["app"]:
                    say("5/7", "resume: using the existing app")
                    return app["id"]
        res = self.con.post("/apps/imports", {"mode": "yaml-content",
                                              "yaml_content": build_dsl(ds_id, llm, self.state.get("openrouter_plugin"),
                                                                        self.shop)})
        if res.get("status") == "pending":
            res = self.con.post(f"/apps/imports/{res['id']}/confirm")
        if res.get("status") not in ("completed", "completed-with-warnings"):
            raise RuntimeError(f"app import failed: {res.get('error') or res}")
        app_id = res["app_id"]
        self.con.post(f"/apps/{app_id}/workflows/publish", {"marked_name": "auto setup"})
        self.state["app_id"] = app_id
        say("5/7", f"imported and published the Chatflow app {self.n['app']}")
        return app_id

    # 6. plugin
    def setup_plugin(self) -> str:
        from build_difypkg import build
        existing = self.plugin(PLUGIN_ID)
        if existing and self.resume:
            say("6/7", "resume: plugin already installed")
            return existing["plugin_unique_identifier"]
        pkg = build()
        up = self.con.upload("/workspaces/current/plugin/upload/pkg", "pkg", pkg.name, pkg.read_bytes(),
                             "application/octet-stream")
        ident = up["unique_identifier"]
        res = self.con.post("/workspaces/current/plugin/install/pkg", {"plugin_unique_identifiers": [ident]})
        if not res.get("all_installed"):
            self.wait_task(res["task_id"])
        self.state["plugin"] = ident
        say("6/7", f"installed plugin {pkg.name} (permanent)")
        return ident

    # 7. endpoint + LINE webhook
    def setup_endpoint(self, plugin_ident: str, app_id: str) -> Optional[str]:
        if not (self.secrets.get("LINE_CHANNEL_SECRET") and self.secrets.get("LINE_CHANNEL_ACCESS_TOKEN")):
            say("7/7", "LINE secrets not in .setup.env yet: endpoint skipped (run the LINE step, then --resume)")
            return None
        self.con.post("/workspaces/current/endpoints/create", {
            "plugin_unique_identifier": plugin_ident, "name": self.n["endpoint"],
            "settings": endpoint_settings(self.secrets, app_id)})
        eps = self.con.get("/workspaces/current/endpoints/list/plugin",
                           params={"plugin_id": PLUGIN_ID, "page": 1, "page_size": 100}).get("endpoints", [])
        ep = next((e for e in eps if e.get("name") == self.n["endpoint"]), eps[0] if eps else None)
        if not ep:
            raise RuntimeError("endpoint was not created")
        webhook = ep["url"].rstrip("/") + "/"
        self.state.update({"endpoint_id": ep["id"], "webhook_url": webhook})
        from core.line_client import LineClient
        line = LineClient(self.secrets["LINE_CHANNEL_ACCESS_TOKEN"])
        ok, msg = line.set_webhook(webhook)
        if not ok:
            raise RuntimeError(f"LINE did not accept the webhook URL: {msg}")
        info = line.get_webhook_info() or {}
        test = line.test_webhook(webhook) or {}
        self.state.update({"webhook_active": info.get("active"), "webhook_test": test.get("success")})
        say("7/7", f"endpoint created; LINE webhook set; test {'OK' if test.get('success') else 'FAILED'}; "
                   f"'Use webhook' {'on' if info.get('active') else 'OFF (turn it on in LINE)'}")
        return webhook


def plan(args) -> None:
    secrets = read_env(SETUP_ENV)
    print("Plan (nothing is changed with --dry-run):")
    print(f"  Dify: {args.dify_url}  mode: {'resume' if args.resume else 'reset (delete old, build again)'}")
    print(f"  shop / bot name (DISPLAY_NAME): {display_name()}  -> {names(display_name())}")
    print(f"  knowledge files: {len(knowledge_files())}")
    for k in ("OPENROUTER_API_KEY", "LINE_CHANNEL_SECRET", "LINE_CHANNEL_ACCESS_TOKEN"):
        print(f"  {k}: {'set (hidden)' if secrets.get(k) else 'MISSING'}")


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="Set up Dify for the LINE bot (Chatflow, knowledge, plugin, endpoint)")
    ap.add_argument("--dify-url", default="https://cloud.dify.ai")
    ap.add_argument("--resume", action="store_true", help="keep what exists instead of resetting")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--timeout", type=int, default=600, help="seconds to wait for the Dify sign-in")
    args = ap.parse_args(argv)
    if args.dry_run:
        plan(args)
        return 0

    from playwright.sync_api import sync_playwright
    from browser_util import close_chrome, launch_chrome
    from dify_console import open_console

    secrets = read_env(SETUP_ENV)
    if not secrets.get("OPENROUTER_API_KEY"):
        # check before touching Dify, so a missing key never leaves a half-reset workspace
        print("FAIL: OPENROUTER_API_KEY is missing in .setup.env (run the OpenRouter step first)")
        return 2
    setup = None
    with sync_playwright() as pw:
        ctx = launch_chrome(pw)
        try:
            try:
                previous = json.loads(STATE_FILE.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                previous = {}
            setup = Setup(open_console(ctx, args.dify_url, args.timeout), secrets, args.resume,
                          display_name(), previous)
            setup.state["dify_url"] = args.dify_url
            setup.check_account()
            setup.reset()
            llm, emb = setup.setup_models()
            ds_id = setup.setup_knowledge(emb)
            app_id = setup.setup_app(ds_id, llm)
            plugin_ident = setup.setup_plugin()
            setup.setup_endpoint(plugin_ident, app_id)
            print("DONE")
            return 0
        except Exception as e:
            print(f"FAIL: {e}")
            return 1
        finally:
            if setup:
                STATE_FILE.write_text(json.dumps(setup.state, ensure_ascii=False, indent=2), encoding="utf-8")
            close_chrome(ctx)


if __name__ == "__main__":
    sys.exit(main())
