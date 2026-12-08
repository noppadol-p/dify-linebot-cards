"""
Wrapper around session.storage: conversation ID persistence, webhook event de-duplication, image cache.

The storage layer is a simple key-value store (values are bytes); no error is raised to the caller,
because a storage failure should not keep the user from getting a reply.
"""
import hashlib
import hmac
import json
import logging
import secrets
import time
from typing import Optional, Tuple

from .constants import DEDUP_MAX_ITEMS, IMAGE_CACHE_TTL_SECONDS

logger = logging.getLogger(__name__)


def conversation_key(channel_secret: str, source: dict) -> str:
    """
    Storage key for the conversation ID. Group > room > user.
    Keeps the 0.0.5 format (channel_secret + "_" + id) so existing conversations continue after an upgrade.
    """
    target = source.get("groupId") or source.get("roomId") or source.get("userId")
    return f"{channel_secret}_{target}"


class ConversationStore:
    """Each LINE target (user / group / room) maps to one Dify conversation_id."""

    def __init__(self, storage, channel_secret: str):
        self.storage = storage
        self.secret = channel_secret

    def key(self, source: dict) -> str:
        return conversation_key(self.secret, source)

    def get_conversation_id(self, source: dict) -> Optional[str]:
        try:
            value = self.storage.get(self.key(source))
            return value.decode("utf-8") if value else None
        except Exception:
            return None

    def set_conversation_id(self, source: dict, conversation_id: str) -> None:
        try:
            self.storage.set(self.key(source), conversation_id.encode("utf-8"))
        except Exception as e:
            logger.warning("Failed to save conversation id: %s", e)

    def clear_conversation(self, source: dict) -> None:
        try:
            self.storage.delete(self.key(source))
        except Exception as e:
            logger.warning("Failed to clear conversation id: %s", e)


class EventDeduper:
    """
    De-duplicate by webhookEventId so Dify is not called twice when LINE redelivers the same event.
    The list is kept in storage, holding only the latest max_items entries.
    """

    def __init__(self, storage, channel_secret: str, max_items: int = DEDUP_MAX_ITEMS):
        self.storage = storage
        # Use a hash of the secret as namespace so endpoints do not interfere, and the secret is never written into a key
        self.key = f"{hashlib.sha256(channel_secret.encode('utf-8')).hexdigest()[:8]}_dedup"
        self.max_items = max_items

    def is_duplicate(self, event_id: Optional[str]) -> bool:
        """Return True if already processed; otherwise record it and return False. Events without an ID are always treated as new."""
        if not event_id:
            return False
        try:
            raw = self.storage.get(self.key)
            seen = json.loads(raw.decode("utf-8")) if raw else []
        except Exception:
            seen = []
        if event_id in seen:
            logger.info("Duplicate webhook event %s skipped", event_id)
            return True
        seen.append(event_id)
        seen = seen[-self.max_items:]
        try:
            self.storage.set(self.key, json.dumps(seen).encode("utf-8"))
        except Exception as e:
            logger.warning("Failed to save dedup list: %s", e)
        return False


class ImageCache:
    """
    Cache LINE images so Dify can fetch them from the plugin's own public URL (no Dify API key needed).

    Token format: <nonce>.<expiry>.<sig>, where sig is an HMAC of nonce and expiry keyed with channel_secret,
    so the token cannot be guessed or tampered with and it expires; the image content is in storage, and the key holds only the nonce.
    """

    def __init__(self, storage, channel_secret: str, ttl_seconds: int = IMAGE_CACHE_TTL_SECONDS):
        self.storage = storage
        self.secret = channel_secret.encode("utf-8")
        self.ns = hashlib.sha256(self.secret).hexdigest()[:8]
        self.ttl = ttl_seconds

    def _sign(self, nonce: str, expiry: str) -> str:
        return hmac.new(self.secret, f"{nonce}.{expiry}".encode("utf-8"), hashlib.sha256).hexdigest()[:32]

    def _key(self, nonce: str) -> str:
        return f"{self.ns}_img_{nonce}"

    def _parse(self, token: str) -> Optional[str]:
        """Verify the token's signature and expiry; return the nonce when valid, otherwise None."""
        try:
            nonce, expiry, sig = token.split(".")
        except (ValueError, AttributeError):
            return None
        if not hmac.compare_digest(self._sign(nonce, expiry), sig):
            return None
        try:
            if time.time() > int(expiry):
                return None
        except ValueError:
            return None
        return nonce

    def put(self, content: bytes, mimetype: str) -> str:
        """Store the image and return a token that can be put in a URL."""
        nonce = secrets.token_hex(16)
        expiry = str(int(time.time()) + self.ttl)
        token = f"{nonce}.{expiry}.{self._sign(nonce, expiry)}"
        # Content format: mimetype + newline + binary content
        self.storage.set(self._key(nonce), mimetype.encode("utf-8") + b"\n" + content)
        return token

    def get(self, token: str) -> Optional[Tuple[bytes, str]]:
        """Get (content, mimetype) by token; return None when the token is invalid, expired or deleted."""
        nonce = self._parse(token)
        if not nonce:
            return None
        try:
            raw = self.storage.get(self._key(nonce))
        except Exception:
            return None
        if not raw:
            return None
        mimetype, _, content = raw.partition(b"\n")
        return content, mimetype.decode("utf-8", "replace")

    def delete(self, token: str) -> None:
        nonce = self._parse(token) or (token.split(".")[0] if token else None)
        if not nonce:
            return
        try:
            self.storage.delete(self._key(nonce))
        except Exception as e:
            logger.debug("Failed to delete cached image: %s", e)
