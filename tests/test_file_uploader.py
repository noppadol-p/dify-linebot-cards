"""
Unit tests for FileUploader.upload_file.

Key points checked:
1. session.file.upload (SDK reverse call) is tried first; on success the Dify REST API is not called.
2. If the session fails and an API key is set, fall back to the REST API path, passing the upload content as an in-memory object (nothing written to /tmp).
3. If the session fails and there is no API key, return None.
"""
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from dify_plugin.invocations.file import UploadFileResponse

from core.dify_service import FileUploader

# Fake image content for tests
CONTENT = b"\xff\xd8fake-jpeg"


def _session_ok():
    """Create a fake session whose upload returns an UploadFileResponse."""
    resp = UploadFileResponse(
        id="file-123", name="a.jpg", size=len(CONTENT), extension="jpg", mime_type="image/jpeg",
        preview_url="https://upload.dify.ai/files/tools/file-123.jpg?sign=abc",
    )
    return SimpleNamespace(file=SimpleNamespace(upload=MagicMock(return_value=resp)))


def _session_fail():
    """Create a fake session whose upload raises (simulates an older Dify without support)."""
    return SimpleNamespace(file=SimpleNamespace(upload=MagicMock(side_effect=RuntimeError("boom"))))


def test_upload_prefers_session_and_skips_api():
    uploader = FileUploader(session=_session_ok(), dify_api_key="should-not-be-used")
    with patch("core.dify_service.requests.post") as post:
        result = uploader.upload_file("a.jpg", CONTENT, "image/jpeg")
    # Files uploaded by the SDK live in the tool_files table owned by an anonymous EndUser, so an App referencing them as tool_file is rejected for owner mismatch;
    # instead reference Dify's signed preview URL as remote_url, which skips the owner check
    assert result == {"transfer_method": "remote_url",
                      "url": "https://upload.dify.ai/files/tools/file-123.jpg?sign=abc", "type": "image"}
    post.assert_not_called()


def test_upload_falls_back_to_tool_file_when_no_preview_url():
    resp = UploadFileResponse(id="file-9", name="a.jpg", size=1, extension="jpg", mime_type="image/jpeg")
    session = SimpleNamespace(file=SimpleNamespace(upload=MagicMock(return_value=resp)))
    result = FileUploader(session=session).upload_file("a.jpg", CONTENT, "image/jpeg")
    assert result == {"tool_file_id": "file-9", "transfer_method": "tool_file", "type": "image"}


def test_upload_falls_back_to_api_without_temp_file():
    uploader = FileUploader(
        session=_session_fail(), dify_base_url="https://api.dify.ai/v1", dify_api_key="key"
    )
    api_resp = MagicMock(status_code=201)
    api_resp.json.return_value = {"id": "api-456", "name": "a.jpg", "mime_type": "image/jpeg"}
    with patch("core.dify_service.requests.post", return_value=api_resp) as post, \
            patch("builtins.open") as opened:
        result = uploader.upload_file("a.jpg", CONTENT, "image/jpeg")
    assert result == {"upload_file_id": "api-456", "transfer_method": "local_file", "type": "image"}
    post.assert_called_once()
    assert post.call_args.args[0] == "https://api.dify.ai/v1/files/upload"
    assert post.call_args.kwargs["headers"] == {"Authorization": "Bearer key"}
    # Upload content must be passed directly as bytes, never written to disk
    _, payload, _ = post.call_args.kwargs["files"]["file"]
    assert payload == CONTENT
    opened.assert_not_called()


def test_upload_returns_none_when_session_fails_and_no_api_key():
    uploader = FileUploader(session=_session_fail(), dify_api_key=None)
    with patch("core.dify_service.requests.post") as post:
        assert uploader.upload_file("a.jpg", CONTENT, "image/jpeg") is None
    post.assert_not_called()


def test_upload_returns_none_when_api_rejects():
    uploader = FileUploader(session=_session_fail(), dify_api_key="key")
    api_resp = MagicMock(status_code=401, text="unauthorized")
    with patch("core.dify_service.requests.post", return_value=api_resp):
        assert uploader.upload_file("a.jpg", CONTENT, "image/jpeg") is None


def _session_with_signed_url(anon_user_id="anon-end-user-id"):
    """Simulate the SDK reverse call that gets a signed upload URL (the URL holds the anonymous EndUser id the daemon uses)."""
    url = f"https://upload.dify.ai/files/upload/for-plugin?timestamp=1&nonce=n&sign=s&user_id={anon_user_id}&tenant_id=t"
    file_ns = SimpleNamespace(
        _backwards_invoke=MagicMock(return_value=iter([{"url": url}])),
        upload=MagicMock(side_effect=AssertionError("SDK upload must not be used when API key is set")),
    )
    return SimpleNamespace(file=file_ns)


def test_upload_with_api_key_uses_rest_api_as_the_same_end_user_dify_will_invoke_with():
    """
    Dify's file owner check requires the uploader to be the same EndUser that calls the App.
    The daemon calls the App as an anonymous EndUser (its id appears as user_id in the signed upload URL),
    so the REST upload must send user=<that id> for Dify to match both to the same EndUser.
    """
    uploader = FileUploader(session=_session_with_signed_url("anon-1"), dify_api_key="key",
                            dify_base_url="https://api.dify.ai/v1")
    api_resp = MagicMock(status_code=201)
    api_resp.json.return_value = {"id": "up-1", "mime_type": "image/jpeg"}
    with patch("core.dify_service.requests.post", return_value=api_resp) as post:
        result = uploader.upload_file("a.jpg", CONTENT, "image/jpeg")
    assert result == {"upload_file_id": "up-1", "transfer_method": "local_file", "type": "image"}
    post.assert_called_once()
    assert post.call_args.args[0] == "https://api.dify.ai/v1/files/upload"
    assert post.call_args.kwargs["data"] == {"user": "anon-1"}


def test_upload_with_api_key_falls_back_to_sdk_when_user_id_cannot_be_resolved():
    file_ns = SimpleNamespace(
        _backwards_invoke=MagicMock(side_effect=RuntimeError("no daemon")),
        upload=MagicMock(return_value=UploadFileResponse(
            id="f-2", name="a.jpg", size=1, extension="jpg", mime_type="image/jpeg", preview_url="https://p/2.jpg")),
    )
    uploader = FileUploader(session=SimpleNamespace(file=file_ns), dify_api_key="key")
    with patch("core.dify_service.requests.post") as post:
        result = uploader.upload_file("a.jpg", CONTENT, "image/jpeg")
    assert result == {"transfer_method": "remote_url", "url": "https://p/2.jpg", "type": "image"}
    post.assert_not_called()
