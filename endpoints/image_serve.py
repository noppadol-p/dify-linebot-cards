"""
Image serving endpoint: GET /img/<token>

Images sent from LINE are first cached in session storage (core.storage.ImageCache),
then this endpoint's public URL is given to Dify as remote_url to fetch. The token carries a signature and expiry,
so it cannot be guessed; after the fetch the webhook endpoint deletes the cached image.
"""
import logging
from typing import Mapping

from werkzeug import Request, Response
from dify_plugin import Endpoint

from core.storage import ImageCache

logger = logging.getLogger(__name__)


class ImageServeEndpoint(Endpoint):
    """Return the cached image content for the token."""

    def _invoke(self, request: Request, values: Mapping, settings: Mapping) -> Response:
        token = values.get("token") if values else None
        secret = settings.get("channel_secret") or ""
        cached = ImageCache(self.session.storage, secret).get(token) if (token and secret) else None
        if not cached:
            return Response(status=404, response="not found", content_type="text/plain")
        content, mimetype = cached
        return Response(
            status=200,
            response=content,
            content_type=mimetype,
            headers={"Content-Length": str(len(content)), "Cache-Control": "private, no-store"},
        )
