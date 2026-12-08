"""
Unit tests for build_messages: turns a Dify answer into a list of LINE messages.
Covers text splitting (5000 characters), image extraction, the 5-message limit, the FlexMessage switch and fallback on failure.
"""
from unittest.mock import patch

from core.formatting import build_messages, split_text


def test_plain_answer_becomes_single_text_message():
    msgs = build_messages("hello", use_flex=False)
    assert msgs == [{"type": "text", "text": "hello"}]


def test_long_answer_is_split_at_newline_under_5000_chars():
    answer = ("a" * 3000) + "\n" + ("b" * 3000)
    msgs = build_messages(answer, use_flex=False)
    assert len(msgs) == 2
    assert msgs[0]["text"] == "a" * 3000
    assert msgs[1]["text"] == "b" * 3000
    assert all(len(m["text"]) <= 5000 for m in msgs)


def test_split_text_hard_cuts_when_no_newline():
    chunks = split_text("x" * 12000, 5000)
    assert [len(c) for c in chunks] == [5000, 5000, 2000]


def test_markdown_images_become_image_messages_and_are_removed_from_text():
    answer = "Here you go ![pic](https://img.example/a.png)"
    msgs = build_messages(answer, use_flex=False)
    assert msgs[0] == {"type": "text", "text": "Here you go"}
    assert msgs[1] == {
        "type": "image",
        "originalContentUrl": "https://img.example/a.png",
        "previewImageUrl": "https://img.example/a.png",
    }


def test_messages_are_capped_at_five():
    answer = " ".join(f"![i]({'https://x.example/%d.png' % i})" for i in range(8))
    msgs = build_messages(answer, use_flex=False)
    assert len(msgs) == 5


def test_flex_is_used_only_for_markdown_answers_when_enabled():
    plain = build_messages("just text", use_flex=True)
    assert plain[0]["type"] == "text"
    rich = build_messages("| a | b |\n|---|---|\n| 1 | 2 |", use_flex=True)
    assert rich[0]["type"] == "flex"
    assert rich[0]["contents"]["type"] == "bubble"


def test_flex_conversion_failure_falls_back_to_text():
    with patch("core.formatting.MdFlexFormatHelper.md_to_flex", side_effect=ValueError("boom")):
        msgs = build_messages("```code```", use_flex=True)
    assert msgs[0]["type"] == "text"
    assert "code" in msgs[0]["text"]


def test_empty_answer_yields_fallback_text():
    msgs = build_messages("", use_flex=False)
    assert len(msgs) == 1 and msgs[0]["type"] == "text" and msgs[0]["text"]


# ---- product cards (nopame fork) ----
from core.formatting import extract_cards as _extract_cards, build_messages as _build


def test_cards_block_becomes_carousel():
    ans = ('แนะนำผ้าโปโลครับ\n```cards\n[{"name":"ผ้าโปโล","code":"DD610","spec":"210 gsm",'
           '"url":"https://www.jongstit.com/th/product/8672","image":"https://www.jongstit.com/en/images/og-1.jpg"}]\n```')
    msgs = _build(ans, False, "ดูสินค้า")
    assert msgs[0] == {"type": "text", "text": "แนะนำผ้าโปโลครับ"}
    flex = msgs[1]
    assert flex["type"] == "flex" and flex["contents"]["type"] == "carousel"
    b = flex["contents"]["contents"][0]
    assert b["hero"]["url"].endswith(".jpg")
    assert "footer" not in b and b["body"]["action"]["uri"].endswith("8672")
    assert b["body"]["contents"][0]["wrap"] is False
    _, c2 = _extract_cards(ans.split("\n", 1)[1], "ดูสินค้า", "micro", True, True)
    b2 = c2["contents"]["contents"][0]
    assert b2["footer"]["contents"][0]["action"]["label"] == "ดูสินค้า" and len(b2["body"]["contents"]) == 3


def test_invalid_json_falls_back_to_text_without_block():
    rest, cards = _extract_cards("hi\n```cards\n[not json\n```")
    assert cards is None and rest == "hi"


def test_non_https_links_dropped():
    _, cards = _extract_cards('```cards\n[{"name":"A","url":"http://x","image":"javascript:1"}]\n```')
    b = cards["contents"]["contents"][0]
    assert "hero" not in b and "footer" not in b


def test_no_block_unchanged():
    assert _build("hello", False)[0]["text"] == "hello"


def test_default_card_size_is_nano():
    _, cards = _extract_cards('```cards\n[{"name":"A","url":"https://x/y","image":"https://x/a.jpg"}]\n```')
    b = cards["contents"]["contents"][0]
    assert b["size"] == "nano" and b["hero"]["aspectRatio"] == "1:1"


def test_more_card_appended():
    block = '```cards\n{"items":[{"name":"A","url":"https://x/1","image":"https://x/a.jpg"}],"more":"ผ้าทำชุดนักเรียน"}\n```'
    _, cards = _extract_cards(block, "View", "nano", False, False, "ดูเพิ่ม", "ดูเพิ่ม: {query}")
    bs = cards["contents"]["contents"]
    assert len(bs) == 2
    act = bs[1]["body"]["action"]
    assert act["type"] == "message" and act["text"] == "ดูเพิ่ม: ผ้าทำชุดนักเรียน"


def test_no_more_card_when_label_empty_or_no_query():
    block = '```cards\n{"items":[{"name":"A"}],"more":"x"}\n```'
    _, c1 = _extract_cards(block, more_label="")
    assert len(c1["contents"]["contents"]) == 1
    _, c2 = _extract_cards('```cards\n[{"name":"A"}]\n```', more_label="ดูเพิ่ม")
    assert len(c2["contents"]["contents"]) == 1


def test_list_template():
    block = '```cards\n{"items":[{"name":"A","code":"C1","gsm":"220 gsm","url":"https://x/1","image":"https://x/a.jpg"},{"name":"B","code":"C2"}],"more":"ชุดนักเรียน"}\n```'
    _, m = _extract_cards(block, "View", "nano", False, False, "ดูเพิ่ม", "ดูเพิ่ม: {query}", "list", "ผ้าแนะนำ · {count} รายการ")
    b = m["contents"]
    assert b["type"] == "bubble" and b["size"] == "mega"
    assert b["header"]["contents"][0]["text"] == "ผ้าแนะนำ · 2 รายการ"
    assert b["header"]["contents"][1]["text"] == "ชุดนักเรียน"
    rows = [r for r in b["body"]["contents"] if r["type"] == "box"]
    assert len(rows) == 2 and rows[0]["action"]["uri"] == "https://x/1"
    assert rows[0]["contents"][1]["contents"][1]["text"] == "C1 · 220 gsm"
    assert b["footer"]["contents"][0]["action"]["text"] == "ดูเพิ่ม: ชุดนักเรียน"


def test_overlay_template_photo_cards_with_dark_bar_and_more_card():
    from core.formatting import extract_cards
    ans = 'hi\n```cards\n{"items":[{"name":"ผ้าเกล็ดปลา","code":"FT232","gsm":"280 gsm","url":"https://x.co/p","image":"https://x.co/a.jpg"},{"name":"no image","code":"X1"}],"more":"ผ้าถัก"}\n```'
    rest, flex = extract_cards(ans, template="overlay", more_label="ดูเพิ่ม", more_message="ดูเพิ่ม: {query}")
    assert rest == "hi"
    bubbles = flex["contents"]["contents"]
    assert flex["contents"]["type"] == "carousel" and len(bubbles) == 3
    photo, bar = bubbles[0]["body"]["contents"]
    assert photo["type"] == "image" and photo["aspectRatio"] == "3:4"
    assert bar["position"] == "absolute" and bar["contents"][1]["text"] == "FT232 · 280 gsm"
    assert bubbles[0]["body"]["action"]["uri"] == "https://x.co/p"
    assert bubbles[1]["body"]["contents"][0]["type"] == "box"  # no image -> dark placeholder
    more = bubbles[2]["body"]
    assert more["action"] == {"type": "message", "label": "ดูเพิ่ม", "text": "ดูเพิ่ม: ผ้าถัก"}


def test_thinking_of_reasoning_models_is_never_sent():
    from core.formatting import build_messages, strip_thinking
    answer = "<think>\nThe customer asks... rule 1\n</think>สวัสดีค่ะ มีสินค้าแนะนำค่ะ"
    assert strip_thinking(answer) == "สวัสดีค่ะ มีสินค้าแนะนำค่ะ"
    assert strip_thinking("reasoning only</think>\nคำตอบ") == "คำตอบ"
    assert strip_thinking("คำตอบ <think>cut off") == "คำตอบ"
    msgs = build_messages(answer, use_flex=False)
    assert all("think" not in str(m) for m in msgs)
