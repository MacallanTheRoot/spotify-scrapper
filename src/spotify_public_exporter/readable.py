"""Pure, deterministic human-readable Markdown renderers."""

from __future__ import annotations

import html
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Iterable
from urllib.parse import urlsplit

from .models import PlaylistExport, PlaylistItem
from .profile_models import (
    BatchManifest,
    BatchPlaylistRecord,
    ProfileDiscovery,
    RelationshipCollection,
)


_MARKDOWN_SPECIAL = "|[]`*_#"


@dataclass(frozen=True, slots=True)
class BatchPlaylistDetails:
    """Extracted details used only to enrich a batch Markdown report."""

    record: BatchPlaylistRecord
    export: PlaylistExport | None = None
    relative_directory: str | None = None


def _escape(value: object | None, *, table: bool = False) -> str:
    if value is None:
        return "—"
    text = str(value).replace("\\", "\\\\")
    text = html.escape(text, quote=False)
    for character in _MARKDOWN_SPECIAL:
        text = text.replace(character, f"\\{character}")
    if table:
        text = " / ".join(part.strip() for part in text.splitlines())
    else:
        text = "  \n".join(text.splitlines())
    return text or "—"


def _inline_code(value: object | None) -> str:
    if value is None:
        return "—"
    return f"`{_escape(value, table=True)}`"


def _spotify_link(label: object | None, url: str | None) -> str:
    escaped = _escape(label, table=True)
    if not url:
        return escaped
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.hostname != "open.spotify.com":
        return escaped
    canonical = f"https://open.spotify.com{parts.path}"
    return f"[{escaped}]({canonical})"


def _local_image_link(label: str, local_path: str | None) -> str | None:
    if not local_path:
        return None
    candidate = PurePosixPath(local_path.replace("\\", "/"))
    if candidate.is_absolute() or ".." in candidate.parts:
        return None
    return f"![{_escape(label, table=True)}]({candidate.as_posix()})"


def _format_utc(value: str | None, *, date_only: bool = False) -> str:
    if not value:
        return "—"
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return _escape(value, table=True)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    parsed = parsed.astimezone(timezone.utc)
    return parsed.strftime("%Y-%m-%d" if date_only else "%Y-%m-%d %H:%M UTC")


def _yes_no(value: bool | None) -> str:
    if value is None:
        return "Unknown"
    return "Yes" if value else "No"


def _completion(value: bool | None, *, requested: bool = True) -> str:
    if not requested:
        return "Not requested"
    if value is None:
        return "Unknown"
    return "Complete" if value else "Partial"


def _status(value: str | None) -> str:
    if not value:
        return "Unknown"
    return {
        "complete": "Complete",
        "partial": "Partial",
        "available": "Available",
        "unavailable": "Unavailable",
        "unsupported": "Unavailable",
        "success": "Complete",
        "failed": "Failed",
        "playable": "Playable",
        "restricted": "Restricted",
        "metadata_not_found": "Unavailable",
        "unknown": "Unknown",
    }.get(value, value.replace("_", " ").title())


def _unique_warnings(values: Iterable[str | None]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        if not value or value in seen:
            continue
        seen.add(value)
        result.append(value)
    return result


def _table(headers: list[str], rows: Iterable[list[object]]) -> list[str]:
    result = [
        "| " + " | ".join(headers) + " |",
        "|" + "|".join("---:" if index == 0 else "---" for index in range(len(headers))) + "|",
    ]
    result.extend("| " + " | ".join(str(cell) for cell in row) + " |" for row in rows)
    return result


def _item_type(item: PlaylistItem) -> str:
    return {
        "track": "Track",
        "episode": "Episode",
        "local_track": "Local track",
        "unavailable": "Unavailable item",
        "unknown": "Unknown",
    }[item.item_type]


def render_playlist_markdown(
    export: PlaylistExport,
    *,
    local_cover_path: str | None = None,
) -> str:
    """Render a complete playlist occurrence report without I/O."""

    playlist = export.playlist
    title = _escape(playlist.name or "Untitled playlist")
    lines = [f"# {title}", "", "> Public Spotify playlist export", ""]
    image = _local_image_link("Playlist cover", local_cover_path)
    if image:
        lines.extend([image, ""])

    duration = playlist.duration.total_duration_formatted
    if not playlist.duration.is_complete:
        duration = f"{duration} (partial)"
    owner = _spotify_link(playlist.owner.name or playlist.owner.id or "Unavailable", playlist.owner.url)
    overview = [
        ["Playlist ID", _inline_code(playlist.id)],
        ["Spotify", _spotify_link("Open playlist", playlist.url)],
        ["Owner", owner],
        ["Visibility", _status(playlist.visibility_label)],
        ["Saves", playlist.save_count if playlist.save_count is not None else "Unavailable"],
        ["Declared items", playlist.declared_item_count if playlist.declared_item_count is not None else "Unavailable"],
        ["Retrieved items", playlist.retrieved_item_count],
        ["Tracks", playlist.music_track_count],
        ["Episodes", playlist.episode_count],
        ["Local items", playlist.local_track_count],
        ["Unavailable items", playlist.unavailable_item_count],
        ["Total duration", _escape(duration, table=True)],
        ["Duration complete", _yes_no(playlist.duration.is_complete)],
        ["Estimated creation date", _format_utc(playlist.estimated_creation_date, date_only=True)],
        ["Exact creation date", "Unavailable"],
        ["Market", _escape(export.source.market, table=True)],
        ["Retrieved at", _format_utc(export.source.retrieved_at)],
    ]
    lines.extend(["## Overview", "", *_table(["Field", "Value"], overview), ""])

    lines.extend(["## Description", ""])
    if playlist.description:
        lines.extend([_escape(playlist.description), ""])
    else:
        lines.extend(["_No description was publicly exposed._", ""])

    lines.extend(
        [
            "## Completeness",
            "",
            f"- Playlist extraction: {_completion(export.completeness.is_complete)}",
            f"- Duration calculation: {_completion(playlist.duration.is_complete)}",
            f"- Missing duration values: {playlist.duration.items_missing_duration}",
            f"- Revision consistency: {'Consistent' if export.completeness.revision_consistent is True else 'Inconsistent' if export.completeness.revision_consistent is False else 'Unknown'}",
            "",
            "## Items",
            "",
        ]
    )
    item_rows: list[list[object]] = []
    has_explicit = False
    for item in export.items:
        name = item.name or "Unavailable item"
        if item.explicit:
            name = f"{name} E"
            has_explicit = True
        creators = ", ".join(item.creators) or "—"
        collection = item.collection.name or "—"
        item_rows.append(
            [
                item.position,
                _spotify_link(name, item.url),
                _escape(creators, table=True),
                _spotify_link(collection, item.collection.url),
                _escape(item.duration_formatted, table=True),
                _format_utc(item.added_at_utc or item.added_at),
                _spotify_link(item.added_by.name or item.added_by.id or "—", item.added_by.url),
                _item_type(item),
                _status(item.availability_status),
            ]
        )
    lines.extend(
        _table(
            ["#", "Title", "Artist / Creator", "Album / Show", "Duration", "Added at", "Added by", "Type", "Availability"],
            item_rows,
        )
    )
    if not item_rows:
        lines.extend(["", "_No playlist items were retrieved._"])
    if has_explicit:
        lines.extend(["", "`E` marks an item Spotify identified as explicit."])

    warnings = _unique_warnings(
        [
            *playlist.warnings,
            *export.completeness.warnings,
            playlist.cover.warning,
            *(warning for item in export.items for warning in item.warnings),
        ]
    )
    if playlist.creation_date is None:
        warnings.insert(0, "Exact playlist creation date is not publicly exposed.")
    if not playlist.duration.is_complete:
        warnings.append("Duration is incomplete because one or more items had no reliable public duration.")
    warnings = _unique_warnings(warnings)
    if warnings:
        lines.extend(["", "## Warnings", ""])
        lines.extend(f"- {_escape(warning)}" for warning in warnings)
    return "\n".join(lines).rstrip() + "\n"


def _relationship_row(name: str, relationship: RelationshipCollection) -> list[object]:
    return [
        name,
        relationship.declared_count if relationship.declared_count is not None else "Unavailable",
        relationship.retrieved_count,
        _completion(relationship.is_complete, requested=relationship.collection_requested),
        "Yes" if relationship.collection_requested else "No",
    ]


def render_profile_markdown(
    discovery: ProfileDiscovery,
    *,
    local_image_path: str | None = None,
) -> str:
    """Render a public-profile metadata and playlist-discovery report without I/O."""

    profile = discovery.profile
    lines = [f"# {_escape(profile.display_name or 'Unnamed profile')}", "", "> Public Spotify profile export", ""]
    image = _local_image_link("Profile image", local_image_path)
    if image:
        lines.extend([image, ""])
    overview = [
        ["User ID", _inline_code(profile.user_id)],
        ["Spotify URI", _inline_code(profile.uri)],
        ["Spotify", _spotify_link("Open profile", profile.url)],
        ["Entity type", _escape(profile.entity_type, table=True)],
        ["Verified", _yes_no(profile.verified)],
        ["Followers", profile.followers.exact_count if profile.followers.exact_count is not None else profile.followers.formatted_count or "Unavailable"],
        ["Following", profile.following.exact_count if profile.following.exact_count is not None else profile.following.formatted_count or "Unavailable"],
        ["Public playlists", profile.public_playlist_count if profile.public_playlist_count is not None else "Unavailable"],
        ["Owned public playlists", profile.owned_public_playlist_count if profile.owned_public_playlist_count is not None else "Unavailable"],
        ["Externally owned published playlists", profile.externally_owned_published_playlist_count if profile.externally_owned_published_playlist_count is not None else "Unavailable"],
        ["Market", _escape(discovery.source.market, table=True)],
        ["Metadata status", _status(profile.metadata_status)],
        ["Playlist discovery", _status(discovery.discovery.status)],
        ["Profile image", "Downloaded" if profile.image.downloaded else "Available" if profile.image.selected_source_url else "Unavailable"],
        ["Retrieved at", _format_utc(discovery.source.retrieved_at)],
    ]
    lines.extend(["## Overview", "", *_table(["Field", "Value"], overview), "", "## Profile text", ""])
    text_fields = [
        ("Description", profile.description),
        ("Biography", profile.biography),
        ("About", profile.about_text),
        ("Status", profile.status_text),
    ]
    available_text = [(label, value) for label, value in text_fields if value]
    if available_text:
        for label, value in available_text:
            lines.extend([f"**{label}:**", "", _escape(value), ""])
    else:
        lines.extend(["_No public biography or description was exposed._", ""])

    rel = discovery.relationships
    relationship_rows = [
        _relationship_row("Followers", rel.followers),
        _relationship_row("Following", rel.following),
        [
            "Public playlists",
            rel.public_playlists.declared_count if rel.public_playlists.declared_count is not None else "Unavailable",
            rel.public_playlists.retrieved_count,
            _completion(rel.public_playlists.is_complete, requested=True),
            "Automatic",
        ],
    ]
    lines.extend(["## Relationships", "", *_table(["Relationship", "Declared", "Retrieved", "Complete", "Collection requested"], relationship_rows), ""])

    if rel.followers.collection_requested:
        lines.extend(["## Public followers", ""])
        follower_rows = []
        for index, follower in enumerate(rel.followers.items, 1):
            user_id = follower.get("user_id")
            url = follower.get("url") or follower.get("profile_url")
            follower_rows.append(
                [
                    follower.get("position") or index,
                    _spotify_link(follower.get("display_name") or "Unnamed profile", url),
                    _inline_code(user_id),
                    _spotify_link("Open profile", url),
                ]
            )
        lines.extend(_table(["#", "Display name", "User ID", "Public profile"], follower_rows))
        if not follower_rows:
            lines.extend(["", "_No public follower identities were retrieved._"])
        lines.append("")
    else:
        lines.extend(["Follower identity collection was not requested.", ""])

    playlist_rows = [
        [
            item.position,
            _spotify_link(item.playlist_name or "Untitled playlist", item.playlist_url),
            _status(item.publication_relationship),
            _inline_code(item.playlist_owner_id),
        ]
        for item in discovery.playlists
    ]
    lines.extend(["## Public playlists", "", *_table(["#", "Playlist", "Owner relationship", "Owner"], playlist_rows)])
    if not playlist_rows:
        lines.extend(["", "_No public playlists were discovered._"])

    warnings = _unique_warnings(
        [
            *profile.warnings,
            profile.image.warning,
            *discovery.discovery.warnings,
            *(warning for relationship in discovery.relationships.model_dump().values() for warning in relationship.get("warnings", [])),
        ]
    )
    if warnings:
        lines.extend(["", "## Warnings", ""])
        lines.extend(f"- {_escape(warning)}" for warning in warnings)
    return "\n".join(lines).rstrip() + "\n"


def render_batch_markdown(
    manifest: BatchManifest,
    *,
    profiles: Iterable[ProfileDiscovery] = (),
    playlists: Iterable[BatchPlaylistDetails] = (),
) -> str:
    """Render one batch summary from the manifest and already extracted results."""

    profile_map = {item.profile.user_id: item for item in profiles}
    details = list(playlists)
    detail_map = {item.record.playlist_id: item for item in details}
    profile_images = sum(1 for item in manifest.profiles if item.profile_image_downloaded)
    summary_rows = [
        ["Profiles processed", manifest.batch.profile_count],
        ["Profiles discovered", sum(item.status != "failed" for item in manifest.profiles)],
        ["Unique playlists", manifest.batch.unique_playlist_count],
        ["Successful exports", manifest.batch.successful_playlist_count],
        ["Partial exports", manifest.batch.partial_playlist_count],
        ["Failed exports", manifest.batch.failed_playlist_count],
        ["Profile images downloaded", profile_images],
        ["Playlist covers downloaded", manifest.batch.cover_download_success_count],
    ]
    lines = ["# Spotify Public Export Report", "", "## Run summary", "", *_table(["Metric", "Value"], summary_rows), ""]

    profile_rows = []
    for record in manifest.profiles:
        discovery = profile_map.get(record.user_id)
        followers = "Unavailable"
        name: object = record.user_id
        if discovery:
            name = discovery.profile.display_name or record.user_id
            relationship = discovery.relationships.followers
            followers = _completion(relationship.is_complete, requested=relationship.collection_requested)
        profile_rows.append(
            [
                _spotify_link(name, record.url),
                _status(record.profile_metadata_status),
                _status(record.playlist_discovery_status or record.status),
                followers,
                "Downloaded" if record.profile_image_downloaded else "Unavailable" if record.profile_image_warning else "Not requested",
            ]
        )
    lines.extend(["## Profiles", "", *_table(["Profile", "Metadata", "Discovery", "Followers", "Profile image"], profile_rows)])
    if not profile_rows:
        lines.extend(["", "_No profiles were processed._"])
    lines.append("")

    playlist_rows = []
    for record in manifest.playlists:
        detail = detail_map.get(record.playlist_id)
        export = detail.export if detail else None
        count: object = export.playlist.retrieved_item_count if export else "Unavailable"
        duration: object = "Unavailable"
        if export:
            duration = export.playlist.duration.total_duration_formatted
            if not export.playlist.duration.is_complete:
                duration = f"{duration} (partial)"
        playlist_rows.append(
            [
                _escape(record.playlist_name or record.playlist_id, table=True),
                count,
                _escape(duration, table=True),
                _status(record.status),
                "Downloaded" if record.output_files.cover else "Not requested",
            ]
        )
    lines.extend(["## Playlists", "", *_table(["Playlist", "Items", "Duration", "Status", "Cover"], playlist_rows)])
    if not playlist_rows:
        lines.extend(["", "_No playlists were processed._"])

    problems: list[str] = []
    problems.extend(item.error or warning for item in manifest.profiles for warning in (item.warnings or [item.error]) if warning or item.error)
    problems.extend(item.error or warning for item in manifest.playlists for warning in (item.warnings or [item.error]) if warning or item.error)
    problems.extend(manifest.input_warnings)
    problems = _unique_warnings(problems)
    lines.extend(["", "## Failures and partial results", ""])
    if problems:
        lines.extend(f"- {_escape(problem)}" for problem in problems)
    else:
        lines.append("_No failures or partial results._")

    paths: list[str] = []
    for record in manifest.profiles:
        if record.profile_output_file:
            profile_directory = Path(record.profile_output_file).parent.name
            paths.append(f"profiles/{profile_directory}/profile.json")
            paths.append(f"profiles/{profile_directory}/profile-readable.md")
    for item in details:
        if item.relative_directory:
            paths.append(f"{item.relative_directory}/playlist-readable.md")
    lines.extend(["", "## Generated files", ""])
    if len(paths) <= 24:
        lines.extend(f"- `{_escape(path, table=True)}`" for path in paths)
    else:
        lines.extend(
            [
                f"- `{len(manifest.profiles)}` profile output director{'y' if len(manifest.profiles) == 1 else 'ies'}`",
                f"- `{len(manifest.playlists)}` playlist output directories",
                "- `batch-manifest.json`",
                "- `batch-readable.md`",
            ]
        )
    return "\n".join(lines).rstrip() + "\n"


def report_local_image_path(local_path: str | None, report_directory: Path) -> str | None:
    """Return a safe report-relative image name only when it is a sibling file."""

    if not local_path:
        return None
    candidate = Path(local_path)
    try:
        if candidate.resolve().parent != report_directory.resolve():
            return None
    except OSError:
        return None
    return candidate.name
