"""Strict normalization of public Spotify profile URLs."""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import unquote, urlsplit

from .errors import InvalidProfileInputError


@dataclass(frozen=True, slots=True)
class ProfileReference:
    user_id: str
    url: str


def parse_profile_reference(value: str) -> ProfileReference:
    candidate = value.strip()
    parsed = urlsplit(candidate)
    if parsed.scheme.lower() != "https" or parsed.hostname != "open.spotify.com":
        raise InvalidProfileInputError(
            "Expected an HTTPS Spotify profile URL: https://open.spotify.com/user/USER_ID"
        )
    if parsed.username or parsed.password or parsed.port is not None:
        raise InvalidProfileInputError("Spotify profile URLs cannot contain credentials or a port")
    raw_segments = parsed.path.split("/")
    if len(raw_segments) != 3 or raw_segments[0] or raw_segments[1] != "user":
        raise InvalidProfileInputError("The Spotify profile URL has unsupported path components")
    raw_id = raw_segments[2]
    if not raw_id:
        raise InvalidProfileInputError("The Spotify user ID is empty")
    lowered = raw_id.lower()
    if "%2f" in lowered or "%5c" in lowered:
        raise InvalidProfileInputError("Encoded path separators are not allowed in Spotify user IDs")
    try:
        user_id = unquote(raw_id, errors="strict")
    except UnicodeDecodeError as exc:
        raise InvalidProfileInputError("The Spotify user ID contains invalid URL encoding") from exc
    if user_id in {".", ".."} or "/" in user_id or "\\" in user_id:
        raise InvalidProfileInputError("Path traversal and path separators are not allowed")
    if any(ord(character) < 32 or ord(character) == 127 for character in user_id):
        raise InvalidProfileInputError("Control characters are not allowed in Spotify user IDs")
    if any(character.isspace() for character in user_id):
        raise InvalidProfileInputError("Whitespace is not allowed in Spotify user IDs")
    return ProfileReference(user_id=user_id, url=f"https://open.spotify.com/user/{user_id}")
