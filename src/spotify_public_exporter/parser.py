"""Parse Spotify web-player playlist response objects into stable models."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .models import CollectionInfo, PlaylistItem, PublicUser
from .time_utils import format_duration, human_utc


@dataclass(slots=True)
class ParsedPage:
    items: list[PlaylistItem]
    failures: int
    warnings: list[str]


def spotify_id(uri: str | None, expected_type: str | None = None) -> str | None:
    if not uri:
        return None
    parts = uri.split(":")
    if len(parts) != 3 or parts[0] != "spotify":
        return None
    if expected_type and parts[1] != expected_type:
        return None
    return parts[2] or None


def spotify_url(uri: str | None) -> str | None:
    if not uri:
        return None
    parts = uri.split(":")
    if len(parts) != 3 or parts[0] != "spotify":
        return None
    if parts[1] not in {"track", "episode", "album", "show", "user", "playlist"}:
        return None
    return f"https://open.spotify.com/{parts[1]}/{parts[2]}"


def public_user(wrapper: Any) -> PublicUser:
    data = wrapper.get("data") if isinstance(wrapper, dict) else None
    if not isinstance(data, dict):
        return PublicUser()
    uri = data.get("uri")
    return PublicUser(
        id=data.get("username") or spotify_id(uri, "user"),
        name=data.get("name"),
        url=spotify_url(uri),
    )


def _explicit(label: Any) -> bool | None:
    if label == "EXPLICIT":
        return True
    if label == "NONE":
        return False
    return None


def _duration(data: dict[str, Any]) -> int | None:
    for key in ("trackDuration", "episodeDuration", "localTrackDuration", "duration"):
        duration = data.get(key)
        value = duration.get("totalMilliseconds") if isinstance(duration, dict) else None
        if isinstance(value, int) and value >= 0:
            return value
    return None


def _track_release(data_v3: dict[str, Any]) -> tuple[str | None, str | None]:
    identity = data_v3.get("identityTrait") or {}
    parent = identity.get("contentHierarchyParent") or {}
    publishing = parent.get("publishingMetadataTrait") or {}
    published = publishing.get("firstPublishedAt") or {}
    return published.get("isoString"), published.get("precision")


def _availability(data: dict[str, Any], *, metadata_found: bool, local: bool = False) -> tuple[str, str | None]:
    if not metadata_found:
        return "metadata_not_found", "METADATA_NOT_FOUND"
    if local:
        return "unknown", "LOCAL_FILE"
    playability = data.get("playability") or {}
    if playability.get("playable") is True:
        return "playable", playability.get("reason")
    reason = playability.get("reason")
    if isinstance(reason, str) and reason:
        return "restricted", reason
    return "unknown", None


def parse_item(raw: dict[str, Any], position: int) -> PlaylistItem:
    wrapper = raw.get("itemV2") or {}
    data = wrapper.get("data") or {}
    data_v3 = (raw.get("itemV3") or {}).get("data") or {}
    typename = data.get("__typename")
    added_at = (raw.get("addedAt") or {}).get("isoString")
    uri = data.get("uri") or data_v3.get("uri")
    duration_ms = _duration(data)
    common = {
        "position": position,
        "occurrence_uid": raw.get("uid"),
        "uri": uri,
        "url": spotify_url(uri),
        "added_at": added_at,
        "added_at_utc": human_utc(added_at),
        "added_by": public_user(raw.get("addedBy")),
        "duration_ms": duration_ms,
        "duration_formatted": format_duration(duration_ms) if duration_ms is not None else None,
    }

    if typename == "Track":
        album = data.get("albumOfTrack") or {}
        artists = data.get("artists") or {}
        release_date, precision = _track_release(data_v3)
        availability, reason = _availability(data, metadata_found=True)
        return PlaylistItem(
            **common,
            id=spotify_id(uri, "track"),
            item_type="track",
            name=data.get("name"),
            creators=[
                item.get("profile", {}).get("name")
                for item in artists.get("items") or []
                if item.get("profile", {}).get("name")
            ],
            collection=CollectionInfo(
                type="album",
                id=spotify_id(album.get("uri"), "album"),
                name=album.get("name"),
                uri=album.get("uri"),
                url=spotify_url(album.get("uri")),
            ),
            release_date=release_date,
            release_date_precision=precision,
            explicit=_explicit((data.get("contentRating") or {}).get("label")),
            is_local=False,
            availability_status=availability,
            availability_reason=reason,
        )

    if typename == "Episode":
        podcast = ((data.get("podcastV2") or {}).get("data") or {})
        publisher = (podcast.get("publisher") or {}).get("name")
        release = data.get("releaseDate") or {}
        availability, reason = _availability(data, metadata_found=True)
        return PlaylistItem(
            **common,
            id=spotify_id(uri, "episode"),
            item_type="episode",
            name=data.get("name"),
            creators=[publisher] if publisher else [],
            collection=CollectionInfo(
                type="show",
                id=spotify_id(podcast.get("uri"), "show"),
                name=podcast.get("name"),
                uri=podcast.get("uri"),
                url=spotify_url(podcast.get("uri")),
            ),
            release_date=release.get("isoString"),
            release_date_precision=release.get("precision"),
            explicit=_explicit((data.get("contentRating") or {}).get("label")),
            is_local=False,
            availability_status=availability,
            availability_reason=reason,
        )

    if typename == "LocalTrack":
        availability, reason = _availability(data, metadata_found=True, local=True)
        local_common = {**common, "url": None}
        return PlaylistItem(
            **local_common,
            id=None,
            item_type="local_track",
            name=data.get("name"),
            creators=[data["artistName"]] if data.get("artistName") else [],
            collection=CollectionInfo(name=data.get("albumName")),
            explicit=None,
            is_local=True,
            availability_status=availability,
            availability_reason=reason,
        )

    if typename == "NotFound" or wrapper.get("__typename") in {
        "TrackResponseWrapper",
        "EpisodeOrChapterResponseWrapper",
    }:
        availability, reason = _availability(data, metadata_found=False)
        return PlaylistItem(
            **common,
            id=spotify_id(uri),
            item_type="unavailable",
            is_local=False,
            availability_status=availability,
            availability_reason=reason,
            warnings=["Spotify did not provide public item metadata; removal cannot be inferred."],
        )

    availability, reason = _availability(data, metadata_found=bool(data))
    return PlaylistItem(
        **common,
        id=spotify_id(uri),
        item_type="unknown",
        name=data.get("name"),
        is_local=bool(uri and uri.startswith("spotify:local:")),
        availability_status=availability,
        availability_reason=reason,
        warnings=[f"Unrecognized Spotify item type: {typename or 'missing'}"],
    )


def parse_page(raw_items: list[Any], offset: int) -> ParsedPage:
    parsed: list[PlaylistItem] = []
    warnings: list[str] = []
    failures = 0
    for index, raw in enumerate(raw_items):
        position = offset + index + 1
        if not isinstance(raw, dict):
            failures += 1
            warnings.append(f"Position {position} was not an object")
            continue
        try:
            parsed.append(parse_item(raw, position))
        except (TypeError, ValueError, KeyError) as exc:
            failures += 1
            warnings.append(f"Position {position} failed validation: {type(exc).__name__}")
    return ParsedPage(items=parsed, failures=failures, warnings=warnings)
