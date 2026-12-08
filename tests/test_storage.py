"""
Unit tests for ConversationStore and EventDeduper.
An in-memory dict simulates session.storage (get/set/delete, values are bytes, get raises when missing).
"""

from core.storage import ConversationStore, EventDeduper


class FakeStorage:
    """Minimal interface of the Dify plugin session.storage."""

    def __init__(self):
        self.data = {}

    def get(self, key):
        if key not in self.data:
            raise KeyError(key)
        return self.data[key]

    def set(self, key, value):
        self.data[key] = value

    def delete(self, key):
        self.data.pop(key, None)


SECRET = "sec"


def test_key_prefers_group_then_room_then_user():
    store = ConversationStore(FakeStorage(), SECRET)
    assert store.key({"userId": "U", "groupId": "G"}) == f"{SECRET}_G"
    assert store.key({"userId": "U", "roomId": "R"}) == f"{SECRET}_R"
    assert store.key({"userId": "U"}) == f"{SECRET}_U"


def test_key_keeps_legacy_format_for_existing_conversations():
    """In 0.0.5 the key is channel_secret + '_' + id; the new version must match to keep existing conversations."""
    store = ConversationStore(FakeStorage(), SECRET)
    assert store.key({"userId": "U123"}) == "sec_U123"


def test_conversation_id_roundtrip_and_clear():
    fs = FakeStorage()
    store = ConversationStore(fs, SECRET)
    src = {"userId": "U"}
    assert store.get_conversation_id(src) is None
    store.set_conversation_id(src, "cid-1")
    assert store.get_conversation_id(src) == "cid-1"
    store.clear_conversation(src)
    assert store.get_conversation_id(src) is None


def test_storage_errors_do_not_propagate():
    class Broken(FakeStorage):
        def set(self, key, value):
            raise RuntimeError("storage down")
    store = ConversationStore(Broken(), SECRET)
    store.set_conversation_id({"userId": "U"}, "cid")  # must not raise
    assert store.get_conversation_id({"userId": "U"}) is None


def test_deduper_flags_second_delivery_of_same_event():
    dedup = EventDeduper(FakeStorage(), SECRET)
    assert dedup.is_duplicate("evt-1") is False
    assert dedup.is_duplicate("evt-1") is True
    assert dedup.is_duplicate("evt-2") is False


def test_deduper_ignores_missing_id_and_bounds_history():
    dedup = EventDeduper(FakeStorage(), SECRET, max_items=3)
    assert dedup.is_duplicate(None) is False
    for i in range(5):
        dedup.is_duplicate(f"e{i}")
    # The oldest one was evicted and counts as unseen
    assert dedup.is_duplicate("e0") is False
    assert dedup.is_duplicate("e4") is True


# ── ImageCache: holds LINE images so Dify can fetch them via a public URL ──────────

from core.storage import ImageCache  # noqa: E402


def test_image_cache_put_get_roundtrip_with_mimetype():
    cache = ImageCache(FakeStorage(), SECRET)
    token = cache.put(b"\xff\xd8jpeg", "image/jpeg")
    assert token and "/" not in token
    assert cache.get(token) == (b"\xff\xd8jpeg", "image/jpeg")


def test_image_cache_rejects_tampered_or_foreign_token():
    fs = FakeStorage()
    cache = ImageCache(fs, SECRET)
    token = cache.put(b"x", "image/png")
    assert cache.get(token[:-1] + ("a" if token[-1] != "a" else "b")) is None
    # A token signed with a different channel secret cannot read this endpoint's images
    assert ImageCache(fs, "other-secret").get(token) is None
    assert cache.get("garbage") is None


def test_image_cache_expires(monkeypatch):
    import core.storage as storage_mod
    now = [1_000_000.0]
    monkeypatch.setattr(storage_mod.time, "time", lambda: now[0])
    cache = ImageCache(FakeStorage(), SECRET, ttl_seconds=60)
    token = cache.put(b"x", "image/png")
    now[0] += 61
    assert cache.get(token) is None


def test_image_cache_delete_removes_entry():
    cache = ImageCache(FakeStorage(), SECRET)
    token = cache.put(b"x", "image/png")
    cache.delete(token)
    assert cache.get(token) is None
    cache.delete(token)  # deleting twice must not raise
