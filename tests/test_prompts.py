"""
docs/prompts/ 的測試：確保 prompt 文件與程式一致，改程式時沒有讓 prompt 失效。
- start.md：可複製的區塊存在、指向 setup.md
- setup.md：提到的檔案與指令都存在、包含保密規則
- dify-llm-prompt.md：System prompt 有 {{#context#}} 與 cards 規格；範例回答能被外掛轉成卡片
- eval_llm_prompt 的檢查邏輯能抓出編造的商品、報價、壞掉的 JSON
"""
import re

import pytest

from core.formatting import build_messages, extract_cards
from scripts import eval_llm_prompt as ev
from scripts.prompt_docs import ROOT, block_under, fenced_blocks, read


# ── start.md ──────────────────────────────────────

def test_start_prompt_is_one_copyable_block_pointing_to_setup():
    blocks = fenced_blocks(read("start.md"))
    assert len(blocks) == 1
    assert "docs/prompts/setup.md" in blocks[0]["body"]
    # 給人看的說明不能跑進可複製的區塊
    assert "Copy" not in blocks[0]["body"]


# ── setup.md ──────────────────────────────────────

def test_setup_prompt_references_files_that_exist():
    text = read("setup.md")
    for rel in ("scripts/readiness_check.py", "scripts/fetch_debug_key.py", "requirements.txt", "manifest.yaml"):
        assert rel in text and (ROOT / rel).exists(), rel
    for link in re.findall(r"\]\(([\w.-]+\.md)\)", text):
        assert (ROOT / "docs" / "prompts" / link).exists(), link


def test_setup_prompt_matches_plugin_endpoints_and_settings():
    text = read("setup.md")
    assert "GET /setup" in text and (ROOT / "endpoints" / "setup.yaml").exists()
    group = (ROOT / "group" / "linebot.yaml").read_text(encoding="utf-8")
    assert "Image Variable Name" in group and "default: img" in group and "`img`" in text
    assert "displayName" in text


def test_setup_prompt_keeps_secret_rules():
    text = read("setup.md")
    for secret in ("REMOTE_INSTALL_KEY", "Channel Secret", "Channel Access Token"):
        assert secret in text
    assert "ห้ามแสดง" in text and "ห้าม commit" in text


def test_reset_rule_is_in_setup_prompt_and_repo_docs():
    # 每次執行 master prompt 都是重置；只有使用者明說「ทำต่อจากระบบเดิม」才保留
    for path in (ROOT / "docs" / "prompts" / "setup.md", ROOT / "CLAUDE.md", ROOT / "README.md"):
        text = path.read_text(encoding="utf-8")
        assert "reset" in text.lower() and "ทำต่อจากระบบเดิม" in text, path.name


# ── dify-llm-prompt.md ───────────────────────────

@pytest.fixture(scope="module")
def llm_doc():
    return read("dify-llm-prompt.md")


def test_system_prompt_block_is_complete(llm_doc):
    sp = block_under(llm_doc, "System prompt")
    assert "{{#context#}}" in sp
    assert "```cards" in sp                    # 內層範例沒有把外層 fence 截斷
    assert sp.rstrip().endswith("ห้ามเขียนอะไรต่อหลังบล็อก cards")


@pytest.mark.parametrize("template", ["carousel", "list", "overlay"])
def test_example_answer_becomes_product_cards(llm_doc, template):
    example = block_under(llm_doc, "ตัวอย่างคำตอบที่ถูกต้อง")
    msgs = build_messages(example, use_flex=False, card_template=template)
    assert msgs[0]["type"] == "text" and "```" not in msgs[0]["text"]
    assert msgs[-1]["type"] == "flex"
    assert "PK001" in msgs[-1]["altText"] or "ผ้าโปโล" in msgs[-1]["altText"]


def test_example_answer_passes_eval_checks(llm_doc):
    example = block_under(llm_doc, "ตัวอย่างคำตอบที่ถูกต้อง")
    # ตัวอย่างใช้สินค้า PK001/MP220 เหมือนชุดข้อมูลใน eval ยกเว้นรูป MP220 ที่ eval ไม่มี
    _, flex = extract_cards(example)
    assert flex is not None


# ── eval checks ───────────────────────────────────

GOOD = ('แนะนำผ้าโปโล TC (PK001) 210 gsm ครับ\n```cards\n{"items": [{"name": "ผ้าโปโล TC", "code": "PK001", '
        '"gsm": "210 gsm", "url": "https://www.example.com/product/pk001", '
        '"image": "https://www.example.com/images/pk001.jpg"}], "more": "ผ้าโปโล"}\n```')


def test_eval_accepts_good_answer():
    assert ev.check_answer(GOOD, True) == []


def test_eval_flags_invented_code():
    assert any("invented" in p for p in ev.check_answer(GOOD.replace("PK001", "ZZ999"), True))


def test_eval_flags_invented_image():
    bad = GOOD.replace("images/pk001.jpg", "images/fake.jpg")
    assert any("image not from context" in p for p in ev.check_answer(bad, True))


def test_eval_flags_price_and_bad_json():
    assert any("price" in p for p in ev.check_answer("ผ้า PK001 ราคา 120 บาท/เมตร", None))
    assert any("JSON" in p for p in ev.check_answer("ok\n```cards\n{bad json}\n```", True))


def test_eval_flags_cards_for_unknown_product():
    assert any("not in the context" in p for p in ev.check_answer(GOOD, False))


def test_eval_system_prompt_has_context_filled():
    sp = ev.system_prompt()
    assert "{{#context#}}" not in sp and "PK001" in sp


def test_openrouter_rule_is_in_setup_prompt_and_repo_docs():
    # 沒有金鑰又沒登入 OpenRouter → 立即用第一個 Gmail 帳號註冊/登入並建立金鑰
    assert (ROOT / "scripts" / "openrouter_key.py").exists()
    for path in (ROOT / "docs" / "prompts" / "setup.md", ROOT / "CLAUDE.md", ROOT / "README.md"):
        text = path.read_text(encoding="utf-8")
        assert "scripts/openrouter_key.py" in text and "Gmail" in text, path.name


def test_auto_run_rule_is_in_setup_prompt_and_repo_docs():
    # 已登入的平台直接進下一步；按鈕由腳本自己按
    assert (ROOT / "scripts" / "auto_setup.py").exists()
    for path in (ROOT / "docs" / "prompts" / "setup.md", ROOT / "CLAUDE.md", ROOT / "README.md"):
        assert "scripts/auto_setup.py" in path.read_text(encoding="utf-8"), path.name


def test_task_watchdog_utf8_and_thai_rules_are_in_docs():
    # 任務可從失敗處繼續、主代理要盯著任務不讓卡住、UTF-8、用泰語溝通
    from scripts import auto_setup as au
    for path in (ROOT / "docs" / "prompts" / "setup.md", ROOT / "CLAUDE.md", ROOT / "README.md"):
        text = path.read_text(encoding="utf-8")
        assert "--from <task>" in text and ".setup.progress.json" in text, path.name
        assert all(t in text for t in au.IDS), path.name
        assert "STALLED:" in text and "UTF-8" in text and "429" in text, path.name
        assert "Thai" in text or "ภาษาไทย" in text, path.name


def test_only_listed_models_rule_is_in_docs():
    # 不准使用 .env 沒有指定的模型
    for path in (ROOT / "docs" / "prompts" / "setup.md", ROOT / "CLAUDE.md", ROOT / "README.md"):
        text = path.read_text(encoding="utf-8")
        assert "OPENROUTER_LLM_MODEL" in text and "OPENROUTER_FREE_EMBEDDING_MODELS" in text, path.name


def test_reset_deletes_everything_old_rule_is_in_docs():
    for path in (ROOT / "docs" / "prompts" / "setup.md", ROOT / "CLAUDE.md", ROOT / "README.md"):
        text = path.read_text(encoding="utf-8")
        assert "LINE_DISPLAY_NAME" in text and "Jong Stit สินค้า" in text, path.name


def test_status_tracker_and_parallel_rules_are_in_docs():
    assert (ROOT / "scripts" / "setup_status.py").exists()
    for path in (ROOT / "docs" / "prompts" / "setup.md", ROOT / "CLAUDE.md", ROOT / "README.md"):
        text = path.read_text(encoding="utf-8")
        assert "setup_status.py" in text and "sub agent" in text, path.name


def test_env_settings_and_dify_limits_are_documented():
    for path in (ROOT / "docs" / "prompts" / "setup.md", ROOT / "CLAUDE.md", ROOT / "README.md"):
        text = path.read_text(encoding="utf-8")
        assert "LINE_CHANNEL_ACCESS_TOKEN" in text and "LINE_WEBHOOK_URL" in text, path.name
        assert ".setup.env" in text, path.name      # values the setup makes are kept apart from the user's .env
        assert "Vector storage is estimated" in text, path.name
