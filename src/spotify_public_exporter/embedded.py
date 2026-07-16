"""Parse Spotify's base64-encoded public page state without executing content."""

from __future__ import annotations

import base64
import json
from typing import Any

from .errors import SpotifyResponseError


def decode_base64_json(value: str) -> dict[str, Any]:
    try:
        padding = "=" * (-len(value) % 4)
        decoded = base64.b64decode(value + padding, validate=True)
        result = json.loads(decoded)
    except (ValueError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SpotifyResponseError("embedded Spotify state was not valid base64 JSON") from exc
    if not isinstance(result, dict):
        raise SpotifyResponseError("embedded Spotify state was not a JSON object")
    return result

