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

The shop / bot name is LINE_DISPLAY_NAME in .env (default "Jong Stit", see .env.example).
It names the app, knowledge and endpoint, and the bot introduces itself with it.

Secrets come from .setup.env (made by the scripts: generated OpenRouter key, LINE_CHANNEL_SECRET,
LINE_CHANNEL_ACCESS_TOKEN; the webhook URL is written back there as LINE_WEBHOOK_URL); a value the user
puts in .env wins (e.g. their own OPENROUTER_API_KEY). Both are git-ignored. They go straight to Dify / LINE and are
never printed. Non-secret ids of what was created are written to .setup.state.json.
"""
import argparse
import json
import re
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
DEFAULT_DISPLAY_NAME = "Jong Stit (V1)"
STATE_FILE = ROOT / ".setup.state.json"
KNOWLEDGE = ROOT / "docs" / "knowledge" / "jongstit"
KNOWLEDGE_DIRS = ("products", "categories", "company")

CRED_NAME = "linebot-cards"
PLUGIN_ID = "nopame/linebot_cards"

OR_PLUGIN = "langgenius/openrouter"
OR_PROVIDER = "langgenius/openrouter/openrouter"
OR_API = "https://openrouter.ai/api/v1"
MARKETPLACE = "https://marketplace.dify.ai/api/v1"

# Only the models named in .env are ever used (no other model, no automatic pick of unlisted ones).
# These defaults are the same as .env.example: paid set = the course deck models (key with credits),
# free set = key without credits.
PAID_LLM = ["z-ai/glm-5.3-flash"]
PAID_EMBED = ["qwen/qwen3-embedding-8b"]
FREE_LLM = ["google/gemma-4-31b-it:free", "nvidia/nemotron-3-ultra-550b-a55b:free", "google/gemma-4-26b-a4b-it:free"]
FREE_EMBED = ["nvidia/nemotron-3.5-embed-8b:free", "nvidia/nemotron-3.5-embed-1b:free"]
MODEL_VARS = {"OPENROUTER_LLM_MODEL": "PAID_LLM", "OPENROUTER_EMBEDDING_MODEL": "PAID_EMBED",
              "OPENROUTER_FREE_LLM_MODELS": "FREE_LLM", "OPENROUTER_FREE_EMBEDDING_MODELS": "FREE_EMBED"}


def model_lists(env_file: Path = None) -> Dict[str, List[str]]:
    """The model lists from .env (comma-separated), falling back to the defaults above."""
    env = read_env(env_file or ENV_FILE)
    out = {}
    for var, name in MODEL_VARS.items():
        items = [m.strip() for m in env.get(var, "").split(",") if m.strip()]
        out[name] = items or list(globals()[name])
    return out

DSL_VERSION = "0.7.0"
# 2-3 products per chunk (split only between products): about 400 chunks = ~14 MB of vector space with
# qwen3 (4096 dims). Dify frees deleted knowledge late, so a reset briefly counts old + new: keep the
# new one under half of the free plan's 50 MB.
CHUNK_TOKENS = 1500
# company documents: one short question/answer per chunk (Dify merges small pieces up to the limit,
# and a long merged chunk hides the one answer that was asked for)
COMPANY_CHUNK_TOKENS = 600


def chunk_tokens(file_name: str) -> int:
    """Chunk size of one ready-made Dify file (each document gets its own rule)."""
    return COMPANY_CHUNK_TOKENS if file_name.startswith("company-") else CHUNK_TOKENS
VECTOR_WAIT = 1860  # seconds: Dify keeps a vector-space reservation for 30 minutes after each upload
KB_GAP = 7          # seconds between knowledge requests (Dify Cloud free plan: ~10 a minute)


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


# .env = only what the user sets; .setup.env = what the scripts get or make (LINE channel values, webhook,
# remote-debug key, generated OpenRouter key). A value the user puts in .env wins.
GENERATED_KEYS = ("INSTALL_METHOD", "REMOTE_INSTALL_HOST", "REMOTE_INSTALL_PORT", "REMOTE_INSTALL_KEY", "GEVENT_RESOLVER",
                  "LINE_CHANNEL_ID", "LINE_CHANNEL_SECRET", "LINE_CHANNEL_ACCESS_TOKEN", "LINE_WEBHOOK_URL")


def read_settings(env_file: Path = None, setup_env: Path = None) -> Dict[str, str]:
    """All settings: .setup.env (made by the scripts), then the non-empty values of .env (the user's) on top."""
    env_file = env_file or ENV_FILE
    merged = read_env(setup_env or env_file.parent / SETUP_ENV.name)
    merged.update({k: v for k, v in read_env(env_file).items() if v.strip()})
    return merged


ENV_SECRETS = ("OPENROUTER_API_KEY", "LINE_CHANNEL_SECRET", "LINE_CHANNEL_ACCESS_TOKEN", "LINE_CHANNEL_NAME",
               "LINE_WEBHOOK_URL")


def load_secrets(setup_env: Path = None, env_file: Path = None) -> Dict[str, str]:
    """Secrets from .setup.env (the generated OpenRouter key); values in .env win: the user's own
    OpenRouter key and the LINE channel values (LINE_CHANNEL_SECRET, LINE_CHANNEL_ACCESS_TOKEN, ...)."""
    secrets = read_env(setup_env or SETUP_ENV)
    env = read_env(env_file or ENV_FILE)
    for k in ENV_SECRETS:
        if env.get(k, "").strip():
            secrets[k] = env[k].strip()
    return secrets


def line_channel_name(env_file: Path = None) -> str:
    """The LINE channel / Official Account to use: LINE_CHANNEL_NAME in .env, else LINE_DISPLAY_NAME."""
    return (read_env(env_file or ENV_FILE).get("LINE_CHANNEL_NAME") or "").strip() or display_name(env_file)


def display_name(env_file: Path = None) -> str:
    """Shop / bot name from .env (LINE_DISPLAY_NAME), else the default."""
    env = read_env(env_file or ENV_FILE)
    # DISPLAY_NAME: the old name of this variable, still read so an older .env keeps working
    return (env.get("LINE_DISPLAY_NAME") or env.get("DISPLAY_NAME") or "").strip() or DEFAULT_DISPLAY_NAME


def names(shop: str) -> Dict[str, str]:
    """Names of what the setup creates; Dify limits dataset names to 40 characters."""
    return {"app": f"{shop} LINE Bot"[:40], "kb": f"{shop} สินค้าและข้อมูลบริษัท"[:40], "endpoint": f"LINE {shop}"[:40]}


DIFY_FILES = ROOT / "docs" / "knowledge" / "dify"


def knowledge_files(root: Path = None) -> List[Path]:
    """The ready-made files for Dify (docs/knowledge/dify/, built by knowledge_build.py and checked by
    knowledge_check.py): one block between blank lines = one chunk."""
    return sorted((root or DIFY_FILES).glob("*.md"))


# Class mode (CLASS_MODE=1 in .env): the whole setup runs as usual, but the FAQ document is not uploaded.
# It is left ready in docs/knowledge/dify/class/ (a sub-folder, so knowledge_files() never picks it up) for
# the learners to upload into the knowledge themselves, after they asked the bot a FAQ-only question and saw
# it fail. scripts/class_check.py checks their upload and asks the same questions again.
CLASS_DIR = DIFY_FILES / "class"
CLASS_SOURCE = "คำถามที่พบบ่อย.md"        # in docs/knowledge/jongstit/company/
CLASS_FILE = "faq.md"
# questions whose answer is ONLY in the FAQ (checked against the other documents), and a word the answer has
CLASS_QUESTIONS = [("ซื้อผ้าปลีกจำนวนน้อยได้ไหม", "ตลาดผ้า"),
                   ("ขอผ้าตัวอย่างได้ไหม", "ฝ่ายขาย"),
                   ("มีผ้าคอตตอน 100% ไหม", "ไม่มี")]


def class_mode(env_file: Path = None) -> bool:
    """CLASS_MODE in .env (a user setting, never in .setup.env): 1 / true / yes / on."""
    return read_env(env_file or ENV_FILE).get("CLASS_MODE", "").strip().lower() in ("1", "true", "yes", "on")


CHECKED = ".checked"   # written by knowledge_check.py when the files pass, with their fingerprint


def files_fingerprint(files: List[Path]) -> str:
    import hashlib
    h = hashlib.sha1()
    for f in files:
        h.update(f.name.encode("utf-8") + b"\0" + f.read_bytes() + b"\0")
    return h.hexdigest()


def knowledge_checked(root: Path = None) -> bool:
    """True when knowledge_check.py passed these exact files (nothing changed since)."""
    root = root or DIFY_FILES
    try:
        return (root / CHECKED).read_text(encoding="utf-8").strip() == files_fingerprint(knowledge_files(root))
    except OSError:
        return False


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


def model_candidates(wanted: List[str], available: Dict[str, int]) -> List[str]:
    """The listed models that exist on OpenRouter, in the listed order. Never any other model."""
    out = [m for m in wanted if m in available]
    if not out:
        raise RuntimeError(f"none of these models is available on OpenRouter: {', '.join(wanted)}")
    return out


def choose_models(paid: bool, llm_ids: Dict[str, int], embed_ids: Dict[str, int],
                  lists: Optional[Dict[str, List[str]]] = None) -> Tuple[str, int, str, int]:
    """Pick (llm, llm_context, embedding, embedding_context) that exist on OpenRouter right now."""
    lists = lists or {"PAID_LLM": PAID_LLM, "PAID_EMBED": PAID_EMBED, "FREE_LLM": FREE_LLM, "FREE_EMBED": FREE_EMBED}
    llm = model_candidates(lists["PAID_LLM"] if paid else lists["FREE_LLM"], llm_ids)[0]
    emb = model_candidates(lists["PAID_EMBED"] if paid else lists["FREE_EMBED"], embed_ids)[0]
    return llm, llm_ids.get(llm) or 32768, emb, embed_ids.get(emb) or 8192


def is_busy(err: Exception) -> bool:
    """A free model that is rate limited upstream right now (try another one / later)."""
    text = str(err).lower()
    return "429" in text or "rate-limited" in text or "rate limited" in text or "too many requests" in text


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
        "multiple_retrieval_config": {"top_k": 8, "reranking_enable": False, "reranking_mode": "reranking_model"},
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


def knowledge_config(file_ids: List[str], embed_model: str, max_tokens: int = None) -> dict:
    """datasets/init body. Products are separated by blank lines, so each chunk is about one product.
    URLs must stay in the text (the bot copies product links and images into the cards)."""
    return {
        "data_source": {"type": "upload_file",
                        "info_list": {"data_source_type": "upload_file", "file_info_list": {"file_ids": file_ids}}},
        "indexing_technique": "high_quality",
        "process_rule": {"mode": "custom", "rules": {
            "pre_processing_rules": [{"id": "remove_extra_spaces", "enabled": True},
                                     {"id": "remove_urls_emails", "enabled": False}],
            "segmentation": {"separator": "\n\n", "max_tokens": max_tokens or CHUNK_TOKENS, "chunk_overlap": 0}}},
        "doc_form": "text_model",
        "doc_language": "Thai",
        "retrieval_model": {"search_method": "hybrid_search", "reranking_enable": False,
                            "reranking_mode": "weighted_score", "top_k": 8, "score_threshold_enabled": False,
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

TASKS = ("reset", "models", "knowledge", "app", "plugin", "endpoint")


def _credential_ids(data, name: str) -> List[str]:
    """credential ids named `name` anywhere in a Dify credentials answer (its shape differs by version)."""
    found: List[str] = []
    if isinstance(data, dict):
        if data.get("credential_name") == name and data.get("credential_id"):
            found.append(data["credential_id"])
        for v in data.values():
            found += _credential_ids(v, name)
    elif isinstance(data, list):
        for v in data:
            found += _credential_ids(v, name)
    return list(dict.fromkeys(found))


class Setup:
    def __init__(self, con, secrets: Dict[str, str], resume: bool, shop: str = DEFAULT_DISPLAY_NAME,
                 previous: Optional[dict] = None):
        self.con, self.secrets, self.resume, self.shop = con, secrets, resume, shop
        self.n = names(shop)
        self.previous = previous or {}     # last run's state: its names are reset too if LINE_DISPLAY_NAME changed
        self.state: Dict[str, object] = {"display_name": shop, "names": self.n}

    # helpers
    def wait_task(self, task_id: str, timeout: int = 600) -> None:
        start = time.time()
        deadline, shown = start + timeout, start
        while time.time() < deadline:
            task = self.con.get(f"/workspaces/current/plugin/tasks/{task_id}").get("task", {})
            status = task.get("status")
            if time.time() - shown >= 30:     # Dify installs the plugin's packages for minutes: keep auto_setup from STALLED
                shown = time.time()
                print(f"  plugin install: {status or 'waiting'} ({int(shown - start)} s)", flush=True)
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
        # always list what was deleted (including 0), so the user and the manual can see the reset really checked
        say("2/7", "reset: looking for apps, knowledge, plugin, endpoints and credentials from earlier runs")
        n = {"apps": self.delete_apps(), "knowledge": self.delete_knowledge()}
        n.update(self.delete_plugin())
        n["credentials"] = self.delete_model_credentials()
        say("2/7", "reset: deleted " + ", ".join(f"{k}={v}" for k, v in n.items()) +
            ("" if any(n.values()) else " (nothing old was found)"))

    # cleaners: each task removes what it made before, so one task can be run again on its own
    def _old_names(self) -> List[dict]:
        return [self.n] + ([self.previous["names"]] if isinstance(self.previous.get("names"), dict) else [])

    def _ours(self, name: str, exact: set) -> bool:
        """A name made by this project: one of our names, or starting with the shop name."""
        shops = {self.shop} | ({self.previous["display_name"]} if self.previous.get("display_name") else set())
        return name in exact or any(name.startswith(shop + " ") for shop in shops)

    def delete_apps(self) -> int:
        """Delete this project's apps from earlier runs (our names, or starting with the shop name)."""
        names, count = set(n["app"] for n in self._old_names()), 0
        for app in self.con.get("/apps", params={"page": 1, "limit": 100}).get("data", []):
            if self._ours(app.get("name") or "", names):
                self.con.delete(f"/apps/{app['id']}")
                say("2/7", f"deleted old app {app.get('name')}")
                count += 1
        return count

    def delete_knowledge(self) -> int:
        """Delete this project's knowledge from earlier runs: our names, and every knowledge whose
        name starts with the shop name (e.g. older "Jong Stit สินค้า" / "Jong Stit เอกสาร"),
        so old vectors do not fill the plan's vector space."""
        names, count = set(n["kb"] for n in self._old_names()), 0
        for ds in self.con.get("/datasets", params={"page": 1, "limit": 100}).get("data", []):
            name = ds.get("name") or ""
            if self._ours(name, names):
                self.con.delete(f"/datasets/{ds['id']}")
                say("2/7", f"deleted old knowledge {name}")
                count += 1
        return count

    def delete_endpoints(self) -> int:
        eps = self.con.get("/workspaces/current/endpoints/list/plugin",
                           params={"plugin_id": PLUGIN_ID, "page": 1, "page_size": 100}).get("endpoints", [])
        for ep in eps:
            self.con.post("/workspaces/current/endpoints/delete", {"endpoint_id": ep["id"]})
        return len(eps)

    def delete_plugin(self) -> Dict[str, int]:
        old = self.plugin(PLUGIN_ID)
        if not old:
            return {"plugin": 0, "endpoints": 0}
        n_eps = self.delete_endpoints()
        try:
            self.con.post("/workspaces/current/plugin/uninstall", {"plugin_installation_id": old["id"]})
            say("2/7", f"removed old plugin and {n_eps} endpoint(s)")
            return {"plugin": 1, "endpoints": n_eps}
        except Exception as e:  # a remote-debug plugin cannot be uninstalled
            say("2/7", f"old plugin kept ({e.__class__.__name__}); {n_eps} endpoint(s) removed")
            return {"plugin": 0, "endpoints": n_eps}

    def wipe_all(self) -> Dict[str, int]:
        """Delete EVERYTHING in the Dify workspace: all apps, knowledge, endpoints and plugins (with
        their model keys), also ones this setup did not make. Only when the user asks for it."""
        n = {"apps": 0, "knowledge": 0, "endpoints": 0, "plugins": 0}
        for app in self.con.get("/apps", params={"page": 1, "limit": 100}).get("data", []):
            self.con.delete(f"/apps/{app['id']}")
            n["apps"] += 1
        for ds in self.con.get("/datasets", params={"page": 1, "limit": 100}).get("data", []):
            self.kb_call(lambda: self.con.delete(f"/datasets/{ds['id']}"))
            n["knowledge"] += 1
        for ep in self.con.get("/workspaces/current/endpoints/list",
                               params={"page": 1, "page_size": 100}).get("endpoints", []):
            self.con.post("/workspaces/current/endpoints/delete", {"endpoint_id": ep["id"]})
            n["endpoints"] += 1
        for pl in self.con.get("/workspaces/current/plugin/list",
                               params={"page": 1, "page_size": 100}).get("plugins", []):
            try:
                self.con.post("/workspaces/current/plugin/uninstall", {"plugin_installation_id": pl["id"]})
                n["plugins"] += 1
            except Exception as e:      # a remote-debug plugin cannot be uninstalled
                say("wipe", f"plugin {pl.get('plugin_id')} kept ({e.__class__.__name__})")
        self.state = {}
        return n

    def inventory(self) -> Dict[str, list]:
        """List what is in the workspace (names only, no keys), to confirm no old data is left after a reset or wipe."""
        inv: Dict[str, list] = {}
        inv["apps"] = [a.get("name") for a in self.con.get("/apps", params={"page": 1, "limit": 100}).get("data", [])]
        inv["knowledge"] = [d.get("name") for d in
                            self.con.get("/datasets", params={"page": 1, "limit": 100}).get("data", [])]
        inv["endpoints"] = [e.get("name") for e in self.con.get(
            "/workspaces/current/endpoints/list", params={"page": 1, "page_size": 100}).get("endpoints", [])]
        inv["plugins"] = [p.get("plugin_id") for p in self.con.get(
            "/workspaces/current/plugin/list", params={"page": 1, "page_size": 100}).get("plugins", [])]
        creds = []
        try:
            for prov in self.con.get("/workspaces/current/model-providers").get("data", []):
                custom = prov.get("custom_configuration") or {}
                creds += [f"{prov.get('provider')}: {c.get('credential_name')}"
                          for c in custom.get("available_credentials") or []]
                creds += [f"{prov.get('provider')}: model {m.get('model')}" for m in custom.get("custom_models") or []]
        except Exception as e:
            creds.append(f"(could not read: {e.__class__.__name__})")
        inv["model credentials"] = creds
        try:
            vs = (self.con.get("/features") or {}).get("vector_space") or {}
            if vs:
                inv["vector space (MB used/limit)"] = [f"{vs.get('size')}/{vs.get('limit')}"]
        except Exception:
            pass
        return inv

    def need(self, *keys: str) -> None:
        missing = [k for k in keys if not self.state.get(k)]
        if missing:
            raise RuntimeError(f"earlier task results missing in {STATE_FILE.name}: {', '.join(missing)} "
                               f"(run the earlier task first)")

    def run_task(self, task: str, alone: bool = False) -> None:
        """One task. alone=True: this task is run by itself (continue from a failed task),
        so first remove what an earlier try of this task left behind."""
        redo = alone and not self.resume
        if task == "reset":
            self.reset()
        elif task == "models":
            if redo:
                self.delete_model_credentials()
            self.setup_models()
        elif task == "knowledge":
            self.need("embedding")
            if redo:
                self.delete_knowledge()
            try:
                self.setup_knowledge(self.state["embedding"])
            except Exception as e:
                if "Vector storage is estimated" not in str(e):
                    raise
                # Dify still counts the space reserved by earlier uploads (30 minutes, renewed by every
                # upload): remove ours, wait without uploading, then try once more
                self.delete_knowledge()
                self.wait_for_vector_space()
                self.setup_knowledge(self.state["embedding"])
        elif task == "app":
            self.need("dataset_id", "llm")
            if redo:
                self.delete_apps()
            self.setup_app(self.state["dataset_id"], self.state["llm"])
        elif task == "plugin":
            if redo:
                self.delete_plugin()
            self.setup_plugin()
        elif task == "endpoint":
            self.need("plugin", "app_id")
            if redo or self.resume:
                self.delete_endpoints()
            self.setup_endpoint(self.state["plugin"], self.state["app_id"])
        else:
            raise ValueError(f"unknown task {task}")

    def delete_model_credentials(self) -> int:
        """Remove the credentials an earlier run added (only ours, by name); returns how many."""
        try:
            providers = self.con.get("/workspaces/current/model-providers").get("data", [])
        except Exception:
            return 0
        prov = next((p for p in providers if p.get("provider") == OR_PROVIDER), None)
        if not prov:
            return 0
        count = 0
        custom = prov.get("custom_configuration") or {}
        for cred in custom.get("available_credentials") or []:
            if cred.get("credential_name") == CRED_NAME:
                self.con.delete(f"/workspaces/current/model-providers/{OR_PROVIDER}/credentials",
                                body={"credential_id": cred["credential_id"]})
                count += 1
        for model in custom.get("custom_models") or []:
            count += self.delete_model_entry(model)
        if count:
            say("2/7", f"removed {count} old OpenRouter credential(s) / model(s) named {CRED_NAME}")
        return count

    def delete_model_entry(self, model: dict, unused_only: bool = False) -> int:
        """Delete one OpenRouter custom model of ours: its credentials named CRED_NAME, then the row.
        Deleting only the row leaves the credential, and Dify keeps listing the model name
        (unadded_to_model_list); seen 2026-12-08 with deepseek / nemotron after a reset."""
        if unused_only and not model.get("unadded_to_model_list"):
            return 0
        ours = [c for c in model.get("available_model_credentials") or [] if c.get("credential_name") == CRED_NAME]
        if not ours:
            return 0
        base = f"/workspaces/current/model-providers/{OR_PROVIDER}/models"
        ref = {"model": model["model"], "model_type": model["model_type"]}
        if not model.get("unadded_to_model_list"):
            self.con.delete(base, body=ref)
        for c in ours:
            self.con.delete(f"{base}/credentials", body={**ref, "credential_id": c["credential_id"]})
        return 1

    def delete_unused_models(self) -> int:
        """Remove our model settings that are no longer in the model list (left by tried models)."""
        try:
            providers = self.con.get("/workspaces/current/model-providers").get("data", [])
        except Exception:
            return 0
        prov = next((p for p in providers if p.get("provider") == OR_PROVIDER), None) or {}
        models = (prov.get("custom_configuration") or {}).get("custom_models") or []
        return sum(self.delete_model_entry(m, unused_only=True) for m in models)

    # 3. OpenRouter
    def setup_models(self) -> Tuple[str, str]:
        key = self.secrets.get("OPENROUTER_API_KEY", "")
        if not key:
            raise RuntimeError("OPENROUTER_API_KEY is missing in .env / .setup.env (run the OpenRouter step first)")
        ident = _get_json(f"{MARKETPLACE}/plugins/{OR_PLUGIN}/versions?page=1&page_size=1")["data"]["versions"][0][
            "unique_identifier"]
        self.state["openrouter_plugin"] = ident
        if not self.plugin(OR_PLUGIN):
            res = self.con.post("/workspaces/current/plugin/install/marketplace", {"plugin_unique_identifiers": [ident]})
            if not res.get("all_installed"):
                self.wait_task(res["task_id"])
            say("3/7", "installed the OpenRouter model plugin")
        paid, llms, embeds = openrouter_models(key)
        say("3/7", f"key has credits: {'yes' if paid else 'no (free models)'}")
        base = f"/workspaces/current/model-providers/{OR_PROVIDER}"
        # Settings of earlier runs come back when the plugin is installed again (reset could not see them
        # while the plugin was gone), so remove ours now, before adding.
        n = self.delete_model_credentials()
        if n:
            say("3/7", f"removed {n} OpenRouter setting(s) left from an earlier run")
        # Provider-level key (the user's decision, 2026-12-08): the OpenRouter plugin lists some models
        # (e.g. z-ai/glm-5.3-flash) as its own predefined models; Dify uses that entry for the app and
        # it needs the provider key, otherwise the app fails with "Model is not configured".
        self.set_provider_key(base, key)
        lists = model_lists()
        llm = self.add_model(base, "llm", model_candidates(lists["PAID_LLM"] if paid else lists["FREE_LLM"], llms),
                             llms,
                             lambda m, ctx: {"api_key": key, "mode": "chat", "context_size": str(ctx),
                                             "max_tokens_to_sample": "4096", "vision_support": "no_support",
                                             "function_calling_type": "no_call"})
        emb = self.add_model(base, "text-embedding",
                             model_candidates(lists["PAID_EMBED"] if paid else lists["FREE_EMBED"], embeds), embeds,
                             lambda m, ctx: {"api_key": key, "context_size": str(ctx)})
        self.con.post("/workspaces/current/default-model", {"model_settings": [
            {"model_type": "llm", "provider": OR_PROVIDER, "model": llm},
            {"model_type": "text-embedding", "provider": OR_PROVIDER, "model": emb}]})
        self.state.update({"llm": llm, "embedding": emb, "paid_models": paid})
        n = self.delete_unused_models()
        if n:
            say("3/7", f"removed {n} unused model setting(s) (models tried but not used)")
        say("3/7", "OpenRouter key and models are set (key hidden)")
        return llm, emb

    def set_provider_key(self, base: str, key: str) -> None:
        """Save the OpenRouter key for the whole provider (name CRED_NAME); the key is never printed."""
        self.con.post(f"{base}/credentials", {"credentials": {"api_key": key}, "name": CRED_NAME})
        say("3/7", f"OpenRouter provider key saved as {CRED_NAME!r} (key hidden)")

    def add_model(self, base: str, model_type: str, candidates: List[str], contexts: Dict[str, int],
                  credentials, rounds: int = 3, wait: int = 60) -> str:
        """Add the first model Dify can validate. A free model that is busy upstream (429) is
        skipped for the next one; when all are busy, wait and try the list again."""
        for r in range(rounds):
            for m in candidates[:6]:
                ctx = contexts.get(m) or (32768 if model_type == "llm" else 8192)
                try:
                    self.con.post(f"{base}/models/credentials", {
                        "model": m, "model_type": model_type, "name": CRED_NAME, "credentials": credentials(m, ctx)})
                    say("3/7", f"{model_type}: {m}")
                    return m
                except Exception as e:
                    if "already exists" in str(e) and not getattr(self, "_retried_" + m, False):
                        # a credential left from an earlier try: remove this model's setting, add again
                        setattr(self, "_retried_" + m, True)
                        self.delete_model_credential(base, m, model_type)
                        say("3/7", f"{model_type}: removed the old setting of {m}; adding it again")
                        return self.add_model(base, model_type, [m] + [c for c in candidates if c != m],
                                              contexts, credentials, rounds, wait)
                    if not is_busy(e):
                        raise
                    say("3/7", f"{model_type}: {m} is busy upstream (429), trying the next model")
            if r < rounds - 1:
                say("3/7", f"all {model_type} models are busy; waiting {wait} s and trying again")
                time.sleep(wait)
        raise RuntimeError(f"every {model_type} model was busy (429); run this task again in a few minutes")

    def delete_model_credential(self, base: str, model: str, model_type: str) -> None:
        """Delete our credential (by name) of one model, then the model's custom setting."""
        try:
            info = self.con.get(f"{base}/models/credentials", params={"model": model, "model_type": model_type})
        except Exception:
            info = {}
        for cid in _credential_ids(info, CRED_NAME):
            self.con.delete(f"{base}/models/credentials",
                            body={"model": model, "model_type": model_type, "credential_id": cid})
        try:
            self.con.delete(f"{base}/models", body={"model": model, "model_type": model_type})
        except Exception:
            pass

    # 4. knowledge
    def setup_knowledge(self, emb: str) -> str:
        if self.resume:
            for ds in self.con.get("/datasets", params={"page": 1, "limit": 100, "keyword": self.n["kb"]}).get("data", []):
                if ds.get("name") == self.n["kb"]:
                    say("4/7", "resume: using the existing knowledge")
                    self.state["dataset_id"] = ds["id"]
                    return ds["id"]
        try:   # vector space of the plan (the free Dify Cloud plan has 50 MB)
            vs = self.con.get("/features").get("vector_space") or {}
            if vs.get("limit"):
                say("4/7", f"vector space used {vs.get('size')} of {vs.get('limit')} MB")
        except Exception:
            pass
        files = knowledge_files()
        if not files:
            raise RuntimeError("no knowledge files; run the crawl and knowledge-check tasks first")
        if not knowledge_checked():
            # never upload to "try it out": every upload reserves vector space for 30 minutes
            raise RuntimeError("the knowledge files were not checked (or changed after the check): "
                               "run python scripts/auto_setup.py --from knowledge-check")
        ids, sizes = [], [chunk_tokens(f.name) for f in files]
        for f in files:
            res = self.con.upload("/files/upload", "file", f.name, f.read_bytes(), "text/markdown",
                                  params={"source": "datasets"})
            ids.append(res["id"])
        say("4/7", f"uploaded {len(ids)} files")
        # one file per request: the free Dify Cloud plan (Sandbox) refuses a batch upload
        res = self.kb_call(lambda: self.con.post("/datasets/init", knowledge_config(ids[:1], emb, sizes[0])))
        ds_id = res["dataset"]["id"]
        self.state["dataset_id"] = ds_id
        self.con.patch(f"/datasets/{ds_id}", {"name": self.n["kb"]})
        batches = [res["batch"]]
        for i, (fid, size) in enumerate(zip(ids[1:], sizes[1:]), 2):
            time.sleep(KB_GAP)       # the free plan allows about 10 knowledge requests a minute
            res = self.kb_call(lambda: self.con.post(f"/datasets/{ds_id}/documents",
                                                     knowledge_config([fid], emb, size)))
            batches.append(res["batch"])
            say("4/7", f"added file {i}/{len(ids)}")
        for n, batch in enumerate(batches, 1):
            self.wait_indexing(ds_id, batch, label=f"file {n}/{len(batches)}")
        say("4/7", f"knowledge {self.n['kb']} is ready ({len(ids)} files)")
        return ds_id

    def wait_for_vector_space(self, seconds: int = None, sleep=None) -> None:
        sleep = sleep or time.sleep
        seconds = VECTOR_WAIT if seconds is None else seconds
        say("4/7", f"vector space is still reserved by earlier uploads: waiting {seconds} s without uploading")
        left = seconds
        while left > 0:
            step = min(60, left)
            sleep(step)
            left -= step
            if left > 0:
                say("4/7", f"vector space: waiting {left} s more (planned wait, not stuck)")

    def kb_call(self, do, tries: int = 6, wait: int = 60):
        """A knowledge request; on the plan's rate limit (HTTP 403/429 'rate limit') wait and try again."""
        for t in range(tries):
            try:
                return do()
            except Exception as e:
                text = str(e).lower()
                if "rate limit" not in text and "429" not in text or t == tries - 1:
                    raise
                say("4/7", f"Dify knowledge rate limit of this plan: waiting {wait} s, then trying again")
                time.sleep(wait)

    def wait_indexing(self, ds_id: str, batch: str, timeout: int = 1800, label: str = "") -> None:
        deadline, last = time.time() + timeout, ""
        while time.time() < deadline:
            docs = self.kb_call(lambda: self.con.get(f"/datasets/{ds_id}/batch/{batch}/indexing-status")).get("data", [])
            done = [d for d in docs if d.get("indexing_status") in ("completed", "error")]
            errors = [d for d in docs if d.get("indexing_status") == "error"]
            segs = sum(d.get("completed_segments") or 0 for d in docs), sum(d.get("total_segments") or 0 for d in docs)
            line = f"indexing {label or 'files'}: {len(done)}/{len(docs)} done, chunks {segs[0]}/{segs[1]}"
            if line != last:
                say("4/7", line)
                last = line
            if docs and len(done) == len(docs):
                if errors:
                    raise RuntimeError("indexing failed: " + "; ".join(str(d.get("error"))[:120] for d in errors))
                return
            time.sleep(10)
        raise TimeoutError("knowledge indexing did not finish in time")

    # 5. app
    def setup_app(self, ds_id: str, llm: str) -> str:
        if self.resume:
            for app in self.con.get("/apps", params={"page": 1, "limit": 100, "name": self.n["app"]}).get("data", []):
                if app.get("name") == self.n["app"]:
                    say("5/7", "resume: using the existing app")
                    self.state["app_id"] = app["id"]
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
            self.state["plugin"] = existing["plugin_unique_identifier"]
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
            say("7/7", "LINE_CHANNEL_SECRET / LINE_CHANNEL_ACCESS_TOKEN are empty in .env: endpoint skipped (run the line task first)")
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
        from fetch_debug_key import update_env
        update_env(SETUP_ENV, {"LINE_WEBHOOK_URL": webhook})    # with the other LINE values the setup made
        from core.line_client import LineClient
        line = LineClient(self.secrets["LINE_CHANNEL_ACCESS_TOKEN"])
        ok, msg = line.set_webhook(webhook)
        if not ok:
            raise RuntimeError(f"LINE did not accept the webhook URL: {msg}")
        info = line.get_webhook_info() or {}
        test = line.test_webhook(webhook) or {}
        self.state.update({"webhook_active": info.get("active"), "webhook_test": test.get("success")})
        say("7/7", f"endpoint created; LINE webhook set; 'Use webhook' {'on' if info.get('active') else 'off'}; "
                   f"test {'OK' if test.get('success') else 'not yet'} (the line-webhook task turns 'Use webhook' "
                   "on and verifies)")
        return webhook


# the Dify page that shows each task's result (for the screenshots / manual):
# (path, what must be on the page before the picture, a button to click first, or "")
RESULT_PAGES = {
    "reset": ("/apps", "", ""),
    "models": ("/integrations/model-provider", "", ""),   # the OpenRouter card; the model in use shows in the app picture
    "knowledge": ("/datasets/{dataset_id}/documents", "table tbody tr", ""),
    "app": ("/app/{app_id}/workflow", ".react-flow__node", ""),
    "plugin": ("/integrations/extension", "button.absolute.inset-0", ""),
    "endpoint": ("/integrations/extension", "button.absolute.inset-0", "plugin-card"),
}


def result_url(dify_url: str, task: str, state: dict) -> Optional[str]:
    page = RESULT_PAGES.get(task)
    try:
        return dify_url.rstrip("/") + page[0].format(**state) if page else None
    except KeyError:
        return None


def show_result(page, dify_url: str, task: str, state: dict, snap) -> None:
    """Open the page that shows the task's result, wait until it is drawn (no grey placeholder boxes,
    no spinner) and save a picture of it for the manual. Never fails the task."""
    from browser_util import wait_ready
    url = result_url(dify_url, task, state)
    if not url:
        return
    _, selector, click = RESULT_PAGES[task]
    try:
        page.goto(url, wait_until="domcontentloaded")
        if not wait_ready(page, selector, timeout=40):
            print(f"  (the {task} page was still loading after 40 s; picture taken anyway)", flush=True)
        if click == "plugin-card":      # our plugin's detail panel: shows the endpoint and its URLs
            page.locator("button.absolute.inset-0").first.click(timeout=5000)
            page.get_by_text(state.get("names", {}).get("endpoint") or "LINE", exact=False).last.wait_for(timeout=15000)
            wait_ready(page, "", timeout=10)
        elif click:
            button = page.get_by_text(re.compile(click)).first
            if button.count():
                button.click(timeout=5000)
                wait_ready(page, "", timeout=10)
        path = snap(page, f"dify-{task}-done")
        if path:
            print(f"  screenshot: {path}", flush=True)
    except Exception as e:
        print(f"  (no screenshot of {task}: {e.__class__.__name__})", flush=True)


def plan(args) -> None:
    secrets = load_secrets()
    print("Plan (nothing is changed with --dry-run):")
    print(f"  Dify: {args.dify_url}  mode: {'resume' if args.resume else 'reset (delete old, build again)'}")
    print(f"  shop / bot name (LINE_DISPLAY_NAME): {display_name()}  -> {names(display_name())}")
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
    ap.add_argument("--only", choices=TASKS, help="run one task by itself (uses the results of earlier tasks)")
    ap.add_argument("--timeout", type=int, default=600, help="seconds to wait for the Dify sign-in")
    ap.add_argument("--wipe-all", action="store_true",
                    help="delete EVERYTHING in the Dify workspace (all apps, knowledge, endpoints, plugins), then stop")
    ap.add_argument("--inventory", action="store_true",
                    help="list what is in the Dify workspace (names only, no keys), then stop")
    args = ap.parse_args(argv)
    if args.dry_run:
        plan(args)
        return 0

    from playwright.sync_api import sync_playwright
    from browser_util import close_chrome, launch_chrome, live_page, snap
    from dify_console import open_console

    secrets = load_secrets()
    if not secrets.get("OPENROUTER_API_KEY"):
        # check before touching Dify, so a missing key never leaves a half-reset workspace
        print("FAIL: OPENROUTER_API_KEY is missing in .env / .setup.env (run the OpenRouter step first)")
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
            if args.only:   # keep the results of the earlier tasks (models, ids)
                setup.state.update({k: v for k, v in previous.items() if k not in ("names", "display_name")})
            setup.state["dify_url"] = args.dify_url
            setup.check_account()
            if args.inventory:
                for k, v in setup.inventory().items():
                    print(f"{k}: {len(v)}" + (" -> " + "; ".join(str(x) for x in v) if v else ""))
                print("DONE (inventory)")
                return 0
            if args.wipe_all:
                n = setup.wipe_all()
                print("DONE (wipe-all): deleted " + ", ".join(f"{k}={v}" for k, v in n.items()))
                return 0
            for task in ([args.only] if args.only else TASKS):
                setup.run_task(task, alone=bool(args.only))
                STATE_FILE.write_text(json.dumps(setup.state, ensure_ascii=False, indent=2), encoding="utf-8")
                show_result(live_page(ctx), args.dify_url, task, setup.state, snap)
            print("DONE" + (f" ({args.only})" if args.only else ""))
            return 0
        except Exception as e:
            print(f"FAIL: {e}")
            try:
                print("  screenshot: " + snap(live_page(ctx), f"dify-{args.only or 'setup'}-failed"))
            except Exception:
                pass
            return 1
        finally:
            if setup:
                STATE_FILE.write_text(json.dumps(setup.state, ensure_ascii=False, indent=2), encoding="utf-8")
            close_chrome(ctx)


if __name__ == "__main__":
    sys.exit(main())
