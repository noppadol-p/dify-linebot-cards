"""
Dify-side services: invoke the Chatflow through the plugin SDK (reverse call) and upload files.
"""
import logging
import traceback
from typing import Any, Dict, Optional, Tuple

import gevent
import requests
from urllib.parse import parse_qs, urlparse

from dify_plugin.core.entities.invocation import InvokeType
from dify_plugin.invocations.file import UploadFileResponse

from .constants import DIFY_TIMEOUT_SECONDS

logger = logging.getLogger(__name__)


class DifyTimeoutError(Exception):
    """Dify did not respond within the time limit."""


class DifyChatService:
    """Invokes the App the user selected in the endpoint settings via session.app.chat.invoke."""

    def __init__(self, session, app_id: str, timeout: float = DIFY_TIMEOUT_SECONDS):
        self.session = session
        self.app_id = app_id
        self.timeout = timeout

    def chat(self, query: str, inputs: Dict[str, Any],
             conversation_id: Optional[str]) -> Tuple[str, Optional[str]]:
        """
        Send one message to the Dify App (blocking mode), waiting at most self.timeout seconds.

        Returns:
            (answer, conversation_id)
        Raises:
            DifyTimeoutError: the timeout was exceeded
        """
        params: Dict[str, Any] = {
            "app_id": self.app_id,
            "query": query,
            "inputs": inputs,
            "response_mode": "blocking",
        }
        if conversation_id:
            params["conversation_id"] = conversation_id

        # The SDK has monkey-patched gevent, so gevent.Timeout can interrupt network I/O that is waiting
        timer = gevent.Timeout(self.timeout, DifyTimeoutError(
            f"Dify did not answer within {self.timeout:g}s"))
        timer.start()
        try:
            response = self.session.app.chat.invoke(**params)
        finally:
            timer.cancel()
        return response.get("answer") or "", response.get("conversation_id")


class FileUploader:
    """
    Uploads files received from LINE to Dify and turns them into the parameter format a Chatflow file variable needs.

    Upload strategy:
    1. Prefer the plugin SDK's session.file.upload (reverse call, no API key needed).
    2. If the SDK upload fails and the user has entered a Dify API key, fall back to the /files/upload REST API.
    """

    def __init__(self, session=None, dify_base_url="https://api.dify.ai/v1", dify_api_key=None):
        self.session = session
        self.dify_base_url = dify_base_url or "https://api.dify.ai/v1"
        self.dify_api_key = dify_api_key

    @staticmethod
    def _to_app_parameter(file_id: str, mimetype: str, via_sdk: bool,
                          preview_url: Optional[str] = None) -> Dict[str, Any]:
        """
        Build the file parameter that app.chat.invoke inputs need from the upload result.

        Three ways to reference a file (tested on Dify Cloud 2026-09):
        - Files from REST /files/upload are in the upload_files table -> local_file + upload_file_id.
        - Files from SDK session.file.upload are in the tool_files table, owned by the daemon's anonymous EndUser,
            but the App runs as its own EndUser, so a tool_file reference is rejected because the owner differs
            ("ToolFile ... not found"); local_file fails right away with "Invalid upload file".
        - So the SDK path prefers the signed preview URL returned by Dify, referenced as remote_url; Dify fetches it itself,
            without the database owner check; only without a preview URL does it fall back to tool_file.
        """
        file_type = UploadFileResponse.Type.from_mime_type(mimetype).value
        if not via_sdk:
            return {"upload_file_id": file_id, "transfer_method": "local_file", "type": file_type}
        if preview_url:
            return {"transfer_method": "remote_url", "url": preview_url, "type": file_type}
        return {"tool_file_id": file_id, "transfer_method": "tool_file", "type": file_type}

    def upload_file(self, filename: str, content: bytes, mimetype: str) -> Optional[Dict[str, Any]]:
        """
        Upload a file to Dify and return the Chatflow file parameter; return None if everything fails.

        Order:
        1. With an API key use REST /files/upload with user=<the anonymous EndUser id the daemon uses to invoke the App>,
              so the uploader and the App runner are the same EndUser and pass Dify's file owner check (required on Dify Cloud, tested).
        2. Otherwise (or if REST fails) use SDK session.file.upload; it is rejected on Dify versions with the owner check,
              but still works on older / self-hosted Dify.
        """
        if self.dify_api_key and self.session is not None:
            user_id = self._resolve_dify_user_id(filename, mimetype)
            if user_id:
                result = self.upload_file_via_api(filename, content, mimetype, user=user_id)
                if result:
                    return result
                logger.warning("REST upload as end user %s failed, trying SDK upload", user_id)
        result = self.upload_file_via_session(filename, content, mimetype)
        if result:
            return result
        if self.dify_api_key:
            logger.info("SDK upload failed, falling back to Dify REST API upload without user")
            return self.upload_file_via_api(filename, content, mimetype)
        logger.error("SDK upload failed and no Dify API key configured; file will be skipped")
        return None

    def _resolve_dify_user_id(self, filename: str, mimetype: str) -> Optional[str]:
        """
        Get the EndUser id the daemon uses for reverse calls from this endpoint.

        The SDK does not expose it directly, but the URL returned by "request a signed upload URL" contains a user_id query parameter,
        and when invoking the App, Dify maps (or creates) the App's EndUser with the same id,
        so using it as the user for the REST upload makes the file owners match.
        """
        try:
            for response in self.session.file._backwards_invoke(
                InvokeType.UploadFile, dict, {"filename": filename, "mimetype": mimetype}
            ):
                url = response.get("url") or ""
                user_id = parse_qs(urlparse(url).query).get("user_id", [None])[0]
                if user_id:
                    return user_id
                break
        except Exception as e:
            logger.warning("Could not resolve Dify end user id from signed upload url: %s", e)
        return None

    def upload_file_via_session(self, filename: str, content: bytes, mimetype: str) -> Optional[Dict[str, Any]]:
        """Upload a file through the plugin SDK's session.file.upload (no API key needed)."""
        if self.session is None:
            return None
        try:
            storage_file = self.session.file.upload(filename=filename, content=content, mimetype=mimetype)
            if not storage_file:
                return None
            return self._to_app_parameter(storage_file.id, getattr(storage_file, "mime_type", None) or mimetype,
                                          via_sdk=True, preview_url=getattr(storage_file, "preview_url", None))
        except Exception as e:
            logger.warning("Error uploading file via session: %s", e)
            logger.debug(traceback.format_exc())
            return None

    def upload_file_via_api(self, filename: str, content: bytes, mimetype: str,
                            user: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """
        Call the Dify /files/upload REST API (needs the App API key). Content is passed as bytes; no temp file is written.

        Args:
            user: end user identifier of the uploader; must be the same EndUser that later invokes the App, or the App cannot read the file
        """
        if not self.dify_base_url or not self.dify_api_key:
            return None
        try:
            upload_url = f"{self.dify_base_url.rstrip('/')}/files/upload"
            headers = {"Authorization": f"Bearer {self.dify_api_key}"}
            files = {"file": (filename, content, mimetype)}
            data = {"user": user} if user else None
            response = requests.post(upload_url, headers=headers, files=files, data=data, timeout=60)
            if response.status_code in (200, 201):
                result = response.json()
                if "id" in result:
                    return self._to_app_parameter(result["id"], result.get("mime_type", mimetype), via_sdk=False)
                logger.error("File upload API response missing id: %s", result)
            else:
                logger.error("File upload API error: %s, %s", response.status_code, response.text[:300])
            return None
        except Exception as e:
            logger.error("Error uploading file via API: %s", e)
            logger.error(traceback.format_exc())
            return None
