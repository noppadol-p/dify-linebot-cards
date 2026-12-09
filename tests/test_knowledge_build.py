"""
Tests for scripts/knowledge_build.py / knowledge_check.py: in the files for Dify, one block (between blank lines) is one chunk,
complete, with a first line saying what it is; overlong blocks are split here keeping the first line; splitting matches Dify's.
"""
from scripts import knowledge_build as kb
from scripts import knowledge_check as kc

P = {"code": "FL01", "name": "ผ้าฟลีซ", "url": "https://x.com/p/fl01", "image": "https://x.com/fl01.jpg",
     "description": "นุ่ม\n\nอุ่น", "specs": {"น้ำหนักผ้า": "200 GSM", "ประเภทผ้า": "ซ้ำ"},
     "fabric_types": ["ผ้าฟลีซ"], "categories": [], "applications": ["ผ้าสำหรับทำ ผ้าห่ม"]}


def test_product_chunk_is_one_complete_block():
    c = kb.product_chunk(P)
    assert "\n\n" not in c and c.splitlines()[0].startswith("สินค้า: ผ้าฟลีซ | รหัส FL01")
    assert "รหัสสินค้า: FL01" in c and "รูปสินค้า: https://x.com/fl01.jpg" in c and "ประเภทผ้า" not in c
    assert kb.product_chunk(P, recommended=True).startswith("สินค้าแนะนำ")


def test_company_questions_get_their_own_chunk(tmp_path):
    doc = tmp_path / "faq.md"
    doc.write_text("# FAQ\n\n## สั่งซื้อ\n\n**ขอผ้าตัวอย่างได้ไหม**\nได้\n\n**ส่งของกี่วัน**\n7 วัน\n", encoding="utf-8")
    chunks = kb.company_chunks(doc)
    assert chunks == ["FAQ > สั่งซื้อ > ขอผ้าตัวอย่างได้ไหม\nได้", "FAQ > สั่งซื้อ > ส่งของกี่วัน\n7 วัน"]


def test_long_block_is_split_keeping_its_first_line():
    block = "หัวข้อ\n" + "\n".join("บรรทัด " * 10 for _ in range(10))
    parts = kb.fit(block, 300)
    assert len(parts) > 1 and all(p.splitlines()[0].startswith("หัวข้อ") for p in parts)
    assert all(kb.tokens(p) <= 300 for p in parts)


def test_chunks_like_dify_merge_small_pieces_only():
    small = "a\nb"
    assert kc.chunks(f"{small}\n\n{small}", 100) == [f"{small}\n\n{small}"]
    big = "ก" * 400                                    # about 800 tokens each
    assert len(kc.chunks(f"{big}\n\n{big}", 1500)) == 2


def test_structure_finds_title_only_and_repeated_chunks(tmp_path):
    f = tmp_path / "company-01-x.md"
    f.write_text("\n\n".join(["สินค้าทั้งหมด"] * 6) + "\n", encoding="utf-8")
    problems = " ".join(kc.check_structure(tmp_path, [f]))
    assert "recommended.md is missing" in problems and "one-line chunk" in problems and "same line" in problems


def test_class_mode_skips_the_faq_questions():
    """Class mode holds the FAQ back, so its questions must not fail the check before the learners upload it."""
    from scripts.dify_setup import CLASS_QUESTIONS
    held = {q for q, _ in CLASS_QUESTIONS}
    assert kc.tests_for(False) == list(kc.TESTS)
    left = kc.tests_for(True)
    assert left and not any(q in held for q, _ in left)
    assert any(q in held for q, _ in kc.TESTS)          # the normal check still asks a FAQ question
