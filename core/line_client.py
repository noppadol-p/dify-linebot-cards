"""
LINE Messaging API wrapper.

Calls the REST API directly with requests instead of the deprecated line-bot-sdk v1 interface.
No method raises network errors to the caller (except download_content),
because the plugin must still return 200 to the LINE webhook when sending a message fails.
"""
import base64
import hashlib
import hmac
import logging
from typing import Dict, List, Optional, Tuple

import requests

from .constants import (
    LINE_API, LINE_DATA_API, LINE_MAX_MESSAGES, LINE_HTTP_TIMEOUT, LINE_DOWNLOAD_TIMEOUT,
)

logger = logging.getLogger(__name__)


def verify_signature(channel_secret: str, body: str, signature: str) -> bool:
    """Module-level signature check function, so the controller can import it directly."""
    return LineClient.verify_signature(channel_secret, body, signature)


def push_target(source: dict) -> dict:
    """Pick the push target from the webhook event source (group > room > user)."""
    if source.get("groupId"):
        return {"type": "group", "id": source["groupId"]}
    if source.get("roomId"):
        return {"type": "room", "id": source["roomId"]}
    return {"type": "user", "id": source.get("userId")}


class LineClient:
    """API client for a single LINE Official Account (one channel access token)."""

    def __init__(self, channel_access_token: str):
        self.token = channel_access_token
        # Authorization header shared by all requests
        self._headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {channel_access_token}",
        }

    # ── Signature ──────────────────────────────────────

    @staticmethod
    def sign(channel_secret: str, body: str) -> str:
        """Compute the HMAC-SHA256 signature (base64) of the body as LINE specifies."""
        digest = hmac.new(channel_secret.encode("utf-8"), body.encode("utf-8"), hashlib.sha256).digest()
        return base64.b64encode(digest).decode("utf-8")

    @staticmethod
    def verify_signature(channel_secret: str, body: str, signature: str) -> bool:
        """Verify X-Line-Signature with a constant-time comparison to prevent timing attacks."""
        if not signature:
            return False
        return hmac.compare_digest(LineClient.sign(channel_secret, body), signature)

    # ── Sending messages ──────────────────────────────

    def send(self, target: dict, reply_token: Optional[str], messages: List[dict]) -> bool:
        """
        Send messages: use reply (free) first when there is a reply token; on failure (e.g. the token expired) use push.

        Returns:
            whether the messages were sent
        """
        messages = messages[:LINE_MAX_MESSAGES]
        if reply_token and self.reply(reply_token, messages):
            return True
        return self.push(target["id"], messages)

    def reply(self, reply_token: str, messages: List[dict]) -> bool:
        """Reply with the reply token; return False when LINE returns non-200 so the caller uses push."""
        try:
            resp = requests.post(
                f"{LINE_API}/bot/message/reply", headers=self._headers,
                json={"replyToken": reply_token, "messages": messages}, timeout=LINE_HTTP_TIMEOUT,
            )
            if resp.status_code == 200:
                return True
            logger.warning("LINE reply failed %s: %s", resp.status_code, resp.text[:200])
        except Exception as e:
            logger.warning("LINE reply error: %s", e)
        return False

    def push(self, to: str, messages: List[dict]) -> bool:
        """Push messages proactively (counts toward the Official Account's monthly quota)."""
        try:
            resp = requests.post(
                f"{LINE_API}/bot/message/push", headers=self._headers,
                json={"to": to, "messages": messages}, timeout=LINE_HTTP_TIMEOUT,
            )
            if resp.status_code == 200:
                return True
            logger.error("LINE push failed %s: %s", resp.status_code, resp.text[:200])
        except Exception as e:
            logger.error("LINE push error: %s", e)
        return False

    # ── Helper APIs ───────────────────────────────────

    def show_loading(self, chat_id: str, seconds: int = 20) -> None:
        """Show the "typing" loading animation; works only in one-on-one chats, all errors are ignored."""
        try:
            resp = requests.post(
                f"{LINE_API}/bot/chat/loading/start", headers=self._headers,
                json={"chatId": chat_id, "loadingSeconds": seconds}, timeout=5,
            )
            if resp.status_code not in (200, 202):
                logger.debug("LINE loading %s: %s", resp.status_code, resp.text[:100])
        except Exception as e:
            logger.debug("LINE loading error: %s", e)

    def get_quota(self) -> Optional[Dict]:
        """
        Get this month's message quota.

        Returns:
            {"type": "limited"|"none", "limit": int|None, "used": int, "remaining": int|None}
            Returns None when the API fails. type none means no limit, and remaining is None.
        """
        try:
            q = requests.get(f"{LINE_API}/bot/message/quota", headers=self._headers, timeout=LINE_HTTP_TIMEOUT)
            if q.status_code != 200:
                logger.warning("LINE quota failed %s: %s", q.status_code, q.text[:200])
                return None
            c = requests.get(f"{LINE_API}/bot/message/quota/consumption",
                             headers=self._headers, timeout=LINE_HTTP_TIMEOUT)
            if c.status_code != 200:
                logger.warning("LINE quota consumption failed %s: %s", c.status_code, c.text[:200])
                return None
            quota, usage = q.json(), c.json()
            limit = quota.get("value") if quota.get("type") == "limited" else None
            used = int(usage.get("totalUsage", 0))
            return {
                "type": quota.get("type"),
                "limit": limit,
                "used": used,
                "remaining": (limit - used) if limit is not None else None,
            }
        except Exception as e:
            logger.warning("LINE quota error: %s", e)
            return None

    def get_profile(self, source: dict) -> Tuple[Optional[str], Optional[str]]:
        """Get the user's display name and profile picture URL; groups and rooms use the member-specific endpoints."""
        uid = source.get("userId")
        if not uid:
            return None, None
        if source.get("groupId"):
            url = f"{LINE_API}/bot/group/{source['groupId']}/member/{uid}"
        elif source.get("roomId"):
            url = f"{LINE_API}/bot/room/{source['roomId']}/member/{uid}"
        else:
            url = f"{LINE_API}/bot/profile/{uid}"
        try:
            resp = requests.get(url, headers=self._headers, timeout=5)
            if resp.status_code == 200:
                data = resp.json()
                return data.get("displayName"), data.get("pictureUrl")
        except Exception as e:
            logger.debug("LINE profile error: %s", e)
        return None, None

    # ── Webhook settings (for the /setup endpoint) ───────

    def set_webhook(self, url: str) -> Tuple[bool, str]:
        """Set the Official Account's webhook URL to url; return (success, error message)."""
        try:
            resp = requests.put(
                f"{LINE_API}/bot/channel/webhook/endpoint", headers=self._headers,
                json={"endpoint": url}, timeout=LINE_HTTP_TIMEOUT,
            )
            if resp.status_code == 200:
                return True, ""
            logger.warning("LINE set webhook failed %s: %s", resp.status_code, resp.text[:200])
            return False, f"LINE API {resp.status_code}: {resp.text[:200]}"
        except Exception as e:
            logger.warning("LINE set webhook error: %s", e)
            return False, str(e)

    def get_webhook_info(self) -> Optional[Dict]:
        """Get the current webhook settings: {"endpoint": str, "active": bool}; return None on failure."""
        try:
            resp = requests.get(f"{LINE_API}/bot/channel/webhook/endpoint",
                                headers=self._headers, timeout=LINE_HTTP_TIMEOUT)
            if resp.status_code == 200:
                return resp.json()
            logger.warning("LINE webhook info failed %s: %s", resp.status_code, resp.text[:200])
        except Exception as e:
            logger.warning("LINE webhook info error: %s", e)
        return None

    def test_webhook(self, url: str) -> Optional[Dict]:
        """Ask LINE to send one test event to url; return LINE's result (including success), or None on failure."""
        try:
            resp = requests.post(f"{LINE_API}/bot/channel/webhook/test", headers=self._headers,
                                 json={"endpoint": url}, timeout=LINE_HTTP_TIMEOUT)
            if resp.status_code == 200:
                return resp.json()
            logger.warning("LINE webhook test failed %s: %s", resp.status_code, resp.text[:200])
        except Exception as e:
            logger.warning("LINE webhook test error: %s", e)
        return None

    def download_content(self, message_id: str) -> bytes:
        """Download the image or file content the user sent; raises on failure for the caller to handle."""
        resp = requests.get(
            f"{LINE_DATA_API}/bot/message/{message_id}/content",
            headers={"Authorization": f"Bearer {self.token}"}, timeout=LINE_DOWNLOAD_TIMEOUT,
        )
        resp.raise_for_status()
        return resp.content
