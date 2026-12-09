import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import class_check as cc  # noqa: E402
import dify_setup as ds  # noqa: E402
import knowledge_build as kb  # noqa: E402

KB = "Shop สินค้าและข้อมูลบริษัท"
RULE = {"mode": "custom", "rules": {"segmentation": {"separator": "\n\n", "max_tokens": 600, "chunk_overlap": 0}}}


class FakeCon:
    def __init__(self, docs, rule=RULE, hits=None):
        self.docs, self.rule, self.hits, self.queries = docs, rule, hits, []

    def get(self, path, params=None):
        if path == "/datasets":
            return {"data": [{"id": "d1", "name": KB}, {"id": "d2", "name": "other"}]}
        if path == "/datasets/d1/documents":
            return {"data": self.docs}
        if path.startswith("/datasets/d1/documents/"):   # document detail: the document's own rule wins
            return {"document_process_rule": self.rule, "dataset_process_rule": {"mode": "custom", "rules": {
                "segmentation": {"separator": "\n\n", "max_tokens": 1500}}}}
        raise AssertionError(path)

    def post(self, path, body):
        assert path == "/datasets/d1/hit-testing"
        self.queries.append(body["query"])
        word = dict(ds.CLASS_QUESTIONS)[body["query"]]
        name = self.hits if self.hits is not None else "faq.md"
        return {"records": [{"segment": {"content": f"... {word} ...", "document": {"name": name}}, "score": 0.8}]}


def faq(**kw):
    return {"id": "f1", "name": "faq.md", "indexing_status": "completed", "enabled": True, **kw}


def test_done_when_uploaded_indexed_and_retrieved():
    con = FakeCon([{"id": "x", "name": "company-01-doc.md", "indexing_status": "completed"}, faq()])
    state, lines = cc.check(con, KB)
    assert state == "DONE"
    assert con.queries == [q for q, _ in ds.CLASS_QUESTIONS]
    assert not [line for line in lines if line.startswith("WARN")]


def test_not_yet_without_faq_document():
    state, lines = cc.check(FakeCon([{"id": "x", "name": "company-01-doc.md"}]), KB)
    assert state == "NOT YET" and "class/faq.md" in lines[-1]


def test_not_yet_without_knowledge():
    state, lines = cc.check(FakeCon([]), "missing name")
    assert state == "NOT YET" and "automatic setup" in lines[-1]


def test_not_yet_while_indexing():
    con = FakeCon([faq(indexing_status="indexing")])
    state, lines = cc.check(con, KB)
    assert state == "NOT YET" and "still indexing" in lines[-1] and not con.queries


def test_not_yet_when_retrieval_misses_the_faq():
    state, lines = cc.check(FakeCon([faq()], hits="company-02-doc.md"), KB)
    assert state == "NOT YET" and "0/3" in lines[-1]


def test_warns_on_automatic_or_long_chunks():
    _, warn = cc.judge_doc(faq(), {"mode": "automatic", "rules": {}})
    assert warn and "automatic" in warn[0]
    _, warn = cc.judge_doc(faq(), {"mode": "custom", "rules": {"segmentation": {"separator": "\n", "max_tokens": 1500}}})
    assert len(warn) == 2


def test_find_faq_accepts_thai_name():
    assert cc.find_faq([{"name": "a.md"}, {"name": "คำถามที่พบบ่อย.md"}])["name"] == "คำถามที่พบบ่อย.md"


def test_class_names_agree_between_build_and_setup():
    assert kb.CLASS_SOURCE == ds.CLASS_SOURCE and kb.CLASS_FILE == ds.CLASS_FILE
    assert ds.CLASS_DIR == ds.DIFY_FILES / kb.CLASS_DIR


def test_class_file_is_never_uploaded(tmp_path):
    (tmp_path / "class").mkdir()
    (tmp_path / "class" / "faq.md").write_text("q\n", encoding="utf-8")
    (tmp_path / "products-a.md").write_text("p\n", encoding="utf-8")
    assert [p.name for p in ds.knowledge_files(tmp_path)] == ["products-a.md"]


def test_class_mode_setting(tmp_path):
    env = tmp_path / ".env"
    env.write_text("CLASS_MODE=1\n", encoding="utf-8")
    assert ds.class_mode(env)
    env.write_text("CLASS_MODE=\n", encoding="utf-8")
    assert not ds.class_mode(env)


def test_class_questions_answer_words_are_in_the_faq_source():
    text = (kb.SOURCE / "company" / kb.CLASS_SOURCE).read_text(encoding="utf-8")
    for _, word in ds.CLASS_QUESTIONS:
        assert word in text


def test_removed_urls_warns_but_keyword_survives():
    """Dify ticks 'remove all URLs and e-mails' by default: the taladpha.com link is cut out, so the check uses
    a Thai word that stays, and warns that the bot lost the links."""
    from scripts import class_check as cc
    from scripts import dify_setup as ds
    rule = {"mode": "custom", "rules": {"segmentation": {"separator": "\n\n", "max_tokens": 600},
                                        "pre_processing_rules": [{"id": "remove_urls_emails", "enabled": True}]}}
    missing, warn = cc.judge_doc({"indexing_status": "completed", "enabled": True}, rule)
    assert not missing and any("URL" in w for w in warn)
    rule["rules"]["pre_processing_rules"][0]["enabled"] = False
    assert not cc.judge_doc({"indexing_status": "completed", "enabled": True}, rule)[1]
    for _, word in ds.CLASS_QUESTIONS:
        assert "://" not in word and "." not in word      # never a word that only lives in a link
