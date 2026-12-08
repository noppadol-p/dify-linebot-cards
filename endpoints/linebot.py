"""
LINE webhook endpoint (controller).

Flow:
    1. Verify X-Line-Signature (constant-time comparison)
    2. Parse events; the Verify button sends an empty list, reply 200 right away
    3. For each event: de-duplicate -> dispatch by type (follow / text / image)
    4. Text and images: show the loading animation -> call Dify (110 s timeout) -> convert to LINE messages -> reply, push on failure
    5. Every error is logged and the user is told; with debug_mode on, the error details are included
    6. Always return 200 to LINE to avoid needless redelivery

The actual logic is in the core/ services; this file only orchestrates.
"""
import json
import logging
import traceback
from typing import Any, Dict, Mapping, Optional

from werkzeug import Request, Response
from dify_plugin import Endpoint

from core.constants import CLEAR_COMMAND, IMAGE_SERVE_PATH, LOADING_SECONDS_TEXT, LOADING_SECONDS_IMAGE
from core.dify_service import DifyChatService, DifyTimeoutError, FileUploader
from core.formatting import build_messages, text_message
from core.line_client import LineClient, push_target, verify_signature
from core.storage import ConversationStore, EventDeduper, ImageCache

logger = logging.getLogger(__name__)

# Friendly error messages shown to the user
MSG_TIMEOUT = "Sorry, the AI took too long to respond. Please try again."
MSG_ERROR = "Sorry, something went wrong. Please try again later."
MSG_CLEARED = "SYSTEM: Session history in Dify cleared."
MSG_IMAGE_FAILED = "Sorry, I couldn't process the image."


def _ok() -> Response:
    return Response(status=200, response="ok", content_type="text/plain")


class LineEndpoint(Endpoint):
    """Receive the LINE webhook, forward the message to the Dify App and reply."""

    def _invoke(self, request: Request, values: Mapping, settings: Mapping) -> Response:
        if not request:
            return _ok()
        body = request.get_data(as_text=True)
        signature = request.headers.get("X-Line-Signature", "")
        secret = settings.get("channel_secret") or ""
        token = settings.get("channel_access_token") or ""

        if not (secret and token):
            logger.error("channel_secret or channel_access_token is not configured")
            return _ok()
        if not verify_signature(secret, body, signature):
            logger.warning("Invalid LINE signature")
            return Response(status=400, response="invalid signature", content_type="text/plain")

        try:
            events = json.loads(body).get("events", [])
        except (json.JSONDecodeError, AttributeError):
            return Response(status=400, response="invalid json", content_type="text/plain")
        if not events:
            # The Verify button in the LINE Console sends empty events
            return _ok()

        line = LineClient(token)
        deduper = EventDeduper(self.session.storage, secret)
        for event in events:
            if deduper.is_duplicate(event.get("webhookEventId")):
                continue
            try:
                self._dispatch(event, line, settings, request)
            except Exception:
                logger.error("Unhandled error while processing LINE event:\n%s", traceback.format_exc())
                self._notify_error(event, line, settings, MSG_ERROR, traceback.format_exc())
        return _ok()

    # ── Dispatch ─────────────────────────────────────

    def _dispatch(self, event: dict, line: LineClient, settings: Mapping, request: Request) -> None:
        etype = event.get("type")
        if etype == "follow":
            welcome = settings.get("welcome_message")
            if welcome and event.get("replyToken"):
                line.send(push_target(event.get("source", {})), event["replyToken"], [text_message(welcome)])
            return
        if etype != "message":
            return
        mtype = event.get("message", {}).get("type")
        logger.info("LINE event type=%s message=%s source=%s", etype, mtype, event.get("source", {}).get("type"))
        if mtype == "text":
            self._on_text(event, line, settings)
        elif mtype == "image":
            self._on_image(event, line, settings, request)
        # Other types such as stickers, videos and locations are not handled for now

    # ── Text messages ────────────────────────────────

    def _on_text(self, event: dict, line: LineClient, settings: Mapping) -> None:
        source = event.get("source", {})
        target = push_target(source)
        reply_token = event.get("replyToken")
        text = event["message"].get("text", "")
        store = ConversationStore(self.session.storage, settings["channel_secret"])

        if text.strip().lower() == CLEAR_COMMAND:
            store.clear_conversation(source)
            line.send(target, reply_token, [text_message(MSG_CLEARED)])
            return

        line.show_loading(target["id"], LOADING_SECONDS_TEXT)
        inputs = self._build_inputs(source, line, settings)
        self._ask_dify_and_reply(text, inputs, source, target, reply_token, line, settings, store)

    # ── Image messages ───────────────────────────────

    def _on_image(self, event: dict, line: LineClient, settings: Mapping, request: Request) -> None:
        img_variable = settings.get("img_variable_name")
        img_prompt = settings.get("img_prompt")
        if not (img_variable and img_prompt):
            # No image variable configured, so images are not handled
            return
        source = event.get("source", {})
        target = push_target(source)
        reply_token = event.get("replyToken")
        message_id = event["message"].get("id")
        secret = settings["channel_secret"]
        store = ConversationStore(self.session.storage, secret)

        line.show_loading(target["id"], LOADING_SECONDS_IMAGE)
        try:
            content = line.download_content(message_id)
        except Exception as e:
            logger.error("Failed to download LINE image %s: %s", message_id, e)
            self._notify_error(event, line, settings, MSG_IMAGE_FAILED, str(e))
            return

        # Get the file parameter:
        #   A. With a Dify API key -> REST upload (as the same EndUser Dify runs the App with); the file goes into Dify
        #   B. Without a key -> cache the image and serve a public URL from the plugin's own /img/<token> endpoint for Dify to fetch
        #   C. Neither available -> SDK upload (works only on older / self-hosted Dify)
        cache_token: Optional[str] = None
        file_param: Optional[Dict[str, Any]] = None
        if settings.get("dify_api_key"):
            file_param = FileUploader(session=self.session, dify_api_key=settings.get("dify_api_key"),
                                      dify_base_url=settings.get("dify_api_url")
                                      ).upload_file(f"{message_id}.jpg", content, "image/jpeg")
        if not file_param:
            public_url = self._public_image_url(request, secret, content, "image/jpeg")
            if public_url:
                cache_token = public_url.rsplit("/", 1)[1]
                file_param = {"transfer_method": "remote_url", "url": public_url, "type": "image"}
        if not file_param:
            file_param = FileUploader(session=self.session).upload_file(f"{message_id}.jpg", content, "image/jpeg")
        if not file_param:
            self._notify_error(event, line, settings, MSG_IMAGE_FAILED, "upload to Dify failed")
            return
        logger.info("Image %s passed to Dify as %s", message_id, file_param)

        inputs = self._build_inputs(source, line, settings)
        # First send as a file list (compatible with the file-list variable in the README example);
        # if the Chatflow sets the variable to a single file, Dify returns "must be a file", so resend as a single object
        inputs[img_variable] = [file_param]
        try:
            self._ask_dify_and_reply(img_prompt, inputs, source, target, reply_token, line, settings, store,
                                     retry_inputs={**inputs, img_variable: file_param},
                                     retry_when="must be a file")
        finally:
            if cache_token:
                ImageCache(self.session.storage, secret).delete(cache_token)

    def _public_image_url(self, request: Request, secret: str, content: bytes, mimetype: str) -> Optional[str]:
        """
        Cache the image and build the plugin's own public image URL.
        When Dify forwards the webhook it adds a Dify-Hook-Url header (this endpoint's public URL); without it, fall back to the Host header.
        """
        base = (request.headers.get("Dify-Hook-Url") or "").strip()
        if not base and request.headers.get("Host"):
            base = f"https://{request.headers['Host']}/"
        if not base:
            logger.warning("Cannot determine public endpoint URL; skipping plugin-served image")
            return None
        try:
            token = ImageCache(self.session.storage, secret).put(content, mimetype)
        except Exception as e:
            logger.warning("Failed to cache image for public serving: %s", e)
            return None
        return f"{base.rstrip('/')}{IMAGE_SERVE_PATH}/{token}"

    # ── Shared ───────────────────────────────────────

    def _build_inputs(self, source: dict, line: LineClient, settings: Mapping) -> Dict[str, Any]:
        """Build the Dify inputs: LINE identifiers, plus the display name if enabled."""
        inputs: Dict[str, Any] = {
            "user_id": source.get("userId"),
            "group_id": source.get("groupId"),
            "room_id": source.get("roomId"),
        }
        if settings.get("pass_display_name", True):
            name, _ = line.get_profile(source)
            var = settings.get("display_name_variable") or "displayName"
            inputs[var] = name or "LINE User"
        return inputs

    def _ask_dify_and_reply(self, query: str, inputs: Dict[str, Any], source: dict, target: dict,
                            reply_token: Optional[str], line: LineClient, settings: Mapping,
                            store: ConversationStore, retry_inputs: Optional[Dict[str, Any]] = None,
                            retry_when: str = "") -> None:
        """
        Call Dify, save the conversation ID and send the answer back to LINE. Errors become friendly messages.

        Args:
            retry_inputs: when the error message from Dify contains the retry_when string, resend once with these inputs
        """
        service = DifyChatService(self.session, app_id=settings["app"]["app_id"])
        conversation_id = store.get_conversation_id(source)
        try:
            try:
                answer, new_cid = service.chat(query, inputs, conversation_id)
            except DifyTimeoutError:
                raise
            except Exception as e:
                if retry_inputs is None or retry_when not in str(e):
                    raise
                logger.info("Dify rejected inputs (%s); retrying with alternate file shape", retry_when)
                answer, new_cid = service.chat(query, retry_inputs, conversation_id)
        except DifyTimeoutError as e:
            logger.error("Dify timeout: %s", e)
            self._send_error(target, reply_token, line, settings, MSG_TIMEOUT, str(e))
            return
        except Exception as e:
            logger.error("Dify invoke failed:\n%s", traceback.format_exc())
            self._send_error(target, reply_token, line, settings, MSG_ERROR, str(e))
            return

        logger.info("Dify answered %d chars, conversation_id=%s", len(answer), new_cid)
        if new_cid:
            store.set_conversation_id(source, new_cid)
        sent = line.send(target, reply_token, build_messages(answer, bool(settings.get("mdtoflex")), settings.get("card_button_label") or "View", settings.get("card_size") or "nano",
                                                       bool(settings.get("card_show_spec")), bool(settings.get("card_show_button")),
                                                       settings.get("card_more_label") if settings.get("card_more_label") is not None else "More",
                                                       settings.get("card_more_message") or "More: {query}",
                                                       settings.get("card_template") or "carousel",
                                                       settings.get("card_list_label") or "Recommended · {count}"))
        logger.info("LINE send %s", "ok" if sent else "FAILED")

    def _notify_error(self, event: dict, line: LineClient, settings: Mapping,
                      friendly: str, detail: str) -> None:
        self._send_error(push_target(event.get("source", {})), event.get("replyToken"),
                         line, settings, friendly, detail)

    @staticmethod
    def _send_error(target: dict, reply_token: Optional[str], line: LineClient, settings: Mapping,
                    friendly: str, detail: str) -> None:
        """With debug_mode on, send the error details back to the LINE user; otherwise only the friendly message."""
        text = f"[DEBUG] {detail}"[-1000:] if settings.get("debug_mode") else friendly
        try:
            line.send(target, reply_token, [text_message(text)])
        except Exception as e:
            logger.error("Failed to send error message to LINE: %s", e)
