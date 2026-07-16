"""Occurrence-oriented CSV export with spreadsheet-formula protection."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

from ..models import PlaylistExport
from ._atomic import atomic_output_path


HEADERS = [
    "playlist_id",
    "playlist_url",
    "playlist_name",
    "playlist_owner_name",
    "declared_item_count",
    "retrieved_item_count",
    "exact_creation_date",
    "estimated_creation_date",
    "creation_date_method",
    "position",
    "occurrence_uid",
    "item_id",
    "item_uri",
    "item_url",
    "item_type",
    "name",
    "creators",
    "collection_type",
    "collection_name",
    "collection_url",
    "release_date",
    "release_date_precision",
    "duration_ms",
    "duration_formatted",
    "explicit",
    "isrc",
    "added_at",
    "added_at_utc",
    "added_by_id",
    "added_by_name",
    "added_by_url",
    "is_local",
    "availability_status",
    "availability_reason",
    "extraction_complete",
]


def safe_cell(value: Any) -> Any:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str) and value.startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def _row(export: PlaylistExport, item: Any) -> dict[str, Any]:
    playlist = export.playlist
    return {
        "playlist_id": playlist.id,
        "playlist_url": playlist.url,
        "playlist_name": playlist.name,
        "playlist_owner_name": playlist.owner.name,
        "declared_item_count": playlist.declared_item_count,
        "retrieved_item_count": playlist.retrieved_item_count,
        "exact_creation_date": playlist.creation_date,
        "estimated_creation_date": playlist.estimated_creation_date,
        "creation_date_method": playlist.creation_date_method,
        "position": item.position,
        "occurrence_uid": item.occurrence_uid,
        "item_id": item.id,
        "item_uri": item.uri,
        "item_url": item.url,
        "item_type": item.item_type,
        "name": item.name,
        "creators": "; ".join(item.creators),
        "collection_type": item.collection.type,
        "collection_name": item.collection.name,
        "collection_url": item.collection.url,
        "release_date": item.release_date,
        "release_date_precision": item.release_date_precision,
        "duration_ms": item.duration_ms,
        "duration_formatted": item.duration_formatted,
        "explicit": item.explicit,
        "isrc": item.isrc,
        "added_at": item.added_at,
        "added_at_utc": item.added_at_utc,
        "added_by_id": item.added_by.id,
        "added_by_name": item.added_by.name,
        "added_by_url": item.added_by.url,
        "is_local": item.is_local,
        "availability_status": item.availability_status,
        "availability_reason": item.availability_reason,
        "extraction_complete": export.completeness.is_complete,
    }


def write_csv(export: PlaylistExport, path: Path) -> Path:
    with atomic_output_path(path) as temporary:
        with temporary.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=HEADERS, extrasaction="ignore")
            writer.writeheader()
            for item in export.items:
                writer.writerow({key: safe_cell(value) for key, value in _row(export, item).items()})
    return path
