"""Spotify playlist URL and URI validation."""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urlsplit

from .errors import InvalidPlaylistInputError


_ID = re.compile(r"^[A-Za-z0-9]{10,64}$")
_URI = re.compile(r"^spotify:playlist:([A-Za-z0-9]{10,64})$")


@dataclass(frozen=True, slots=True)
class PlaylistReference:
    id: str
    uri: str
    url: str


def parse_playlist_reference(value: str) -> PlaylistReference:
    candidate = value.strip()
    uri_match = _URI.fullmatch(candidate)
    if uri_match:
        playlist_id = uri_match.group(1)
        return PlaylistReference(
            id=playlist_id,
            uri=f"spotify:playlist:{playlist_id}",
            url=f"https://open.spotify.com/playlist/{playlist_id}",
        )

    parsed = urlsplit(candidate)
    if parsed.scheme != "https" or parsed.hostname != "open.spotify.com":
        raise InvalidPlaylistInputError(
            "Expected https://open.spotify.com/playlist/PLAYLIST_ID or spotify:playlist:PLAYLIST_ID"
        )
    segments = [segment for segment in parsed.path.split("/") if segment]
    if len(segments) != 2 or segments[0] != "playlist":
        supplied_type = segments[0] if segments else "unknown"
        raise InvalidPlaylistInputError(
            f"Unsupported Spotify URL type '{supplied_type}'; only playlist URLs are accepted"
        )
    playlist_id = segments[1]
    if not _ID.fullmatch(playlist_id):
        raise InvalidPlaylistInputError("The Spotify playlist ID is malformed")
    return PlaylistReference(
        id=playlist_id,
        uri=f"spotify:playlist:{playlist_id}",
        url=f"https://open.spotify.com/playlist/{playlist_id}",
    )

