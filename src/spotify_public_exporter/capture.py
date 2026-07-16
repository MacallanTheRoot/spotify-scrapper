"""Safe runtime capture of Spotify's anonymous browser request template."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from playwright.sync_api import Page, Response

from .errors import RequestCaptureError


REPLAY_HEADER_ALLOWLIST = frozenset(
    {
        "authorization",
        "client-token",
        "app-platform",
        "spotify-app-version",
        "content-type",
    }
)


@dataclass(slots=True)
class RuntimeRequestTemplate:
    """Memory-only values required to replay the browser's playlist request."""

    url: str
    payload: dict[str, Any]
    headers: dict[str, str]
    initial_response: dict[str, Any]

    def payload_for(self, *, playlist_uri: str, offset: int, limit: int) -> dict[str, Any]:
        copied = json.loads(json.dumps(self.payload))
        variables = copied.setdefault("variables", {})
        variables["uri"] = playlist_uri
        variables["offset"] = offset
        variables["limit"] = limit
        return copied


class PlaylistRequestCapture:
    """Capture fetchPlaylist without exposing its credentials or headers."""

    def __init__(self, playlist_uri: str) -> None:
        self.playlist_uri = playlist_uri
        self.template: RuntimeRequestTemplate | None = None
        self.error: str | None = None

    def on_response(self, response: Response) -> None:
        if self.template is not None:
            return
        request = response.request
        if "api-partner.spotify.com/pathfinder/" not in request.url:
            return
        try:
            payload = json.loads(request.post_data or "{}")
            if payload.get("operationName") != "fetchPlaylist":
                return
            if (payload.get("variables") or {}).get("uri") != self.playlist_uri:
                return
            if response.status != 200:
                raise RequestCaptureError(f"Spotify fetchPlaylist returned HTTP {response.status}")
            body = response.json()
            if not isinstance(body, dict):
                raise RequestCaptureError("Spotify fetchPlaylist response was not a JSON object")
            all_headers = request.all_headers()
            replay_headers = {
                key: value
                for key, value in all_headers.items()
                if key.lower() in REPLAY_HEADER_ALLOWLIST
            }
            if "authorization" not in {key.lower() for key in replay_headers}:
                raise RequestCaptureError("anonymous browser request omitted Authorization")
            if "client-token" not in {key.lower() for key in replay_headers}:
                raise RequestCaptureError("anonymous browser request omitted client-token")
            self.template = RuntimeRequestTemplate(
                url=response.url,
                payload=payload,
                headers=replay_headers,
                initial_response=body,
            )
        except RequestCaptureError as exc:
            self.error = str(exc)
        except Exception as exc:  # Playwright event callback boundary
            self.error = f"request capture failed: {type(exc).__name__}"

    def wait(self, page: Page, timeout_ms: int = 30_000) -> RuntimeRequestTemplate:
        elapsed = 0
        interval = 250
        while elapsed < timeout_ms and self.template is None and self.error is None:
            page.wait_for_timeout(interval)
            elapsed += interval
        if self.error:
            raise RequestCaptureError(self.error)
        if self.template is None:
            raise RequestCaptureError("timed out waiting for Spotify fetchPlaylist request")
        return self.template

