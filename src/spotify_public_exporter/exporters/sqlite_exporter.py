"""SQLite export preserving playlist occurrence order and duplicate tracks."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from ..models import PlaylistExport
from ._atomic import atomic_output_path


SCHEMA = """
CREATE TABLE metadata (
    key TEXT PRIMARY KEY,
    value_json TEXT NOT NULL
);
CREATE TABLE playlist (
    id TEXT PRIMARY KEY,
    url TEXT NOT NULL,
    name TEXT,
    description TEXT,
    owner_id TEXT,
    owner_name TEXT,
    owner_url TEXT,
    save_count INTEGER,
    declared_item_count INTEGER,
    retrieved_item_count INTEGER NOT NULL,
    exact_creation_date TEXT,
    estimated_creation_date TEXT,
    creation_date_method TEXT,
    last_modified_at TEXT,
    revision_id TEXT,
    total_duration_ms INTEGER NOT NULL,
    total_duration_formatted TEXT NOT NULL,
    cover_source_url TEXT,
    cover_downloaded INTEGER NOT NULL,
    cover_local_path TEXT,
    cover_content_type TEXT,
    cover_size_bytes INTEGER,
    cover_sha256 TEXT,
    cover_warning TEXT
);
CREATE TABLE items (
    position INTEGER PRIMARY KEY,
    occurrence_uid TEXT,
    item_id TEXT,
    uri TEXT,
    url TEXT,
    item_type TEXT NOT NULL,
    name TEXT,
    creators_json TEXT NOT NULL,
    collection_type TEXT,
    collection_id TEXT,
    collection_name TEXT,
    collection_uri TEXT,
    collection_url TEXT,
    release_date TEXT,
    release_date_precision TEXT,
    duration_ms INTEGER,
    duration_formatted TEXT,
    explicit INTEGER,
    isrc TEXT,
    added_at TEXT,
    added_at_utc TEXT,
    added_by_id TEXT,
    added_by_name TEXT,
    added_by_url TEXT,
    is_local INTEGER NOT NULL,
    availability_status TEXT NOT NULL,
    availability_reason TEXT,
    warnings_json TEXT NOT NULL
);
"""


def write_sqlite(export: PlaylistExport, path: Path) -> Path:
    with atomic_output_path(path) as temporary:
        connection = sqlite3.connect(temporary)
        try:
            with connection:
                connection.executescript(SCHEMA)
                connection.executemany(
                    "INSERT INTO metadata(key, value_json) VALUES (?, ?)",
                    [
                        ("schema_version", json.dumps(export.schema_version)),
                        ("source", export.source.model_dump_json()),
                        ("completeness", export.completeness.model_dump_json()),
                    ],
                )
                playlist = export.playlist
                cover = playlist.cover
                connection.execute(
                    """INSERT INTO playlist VALUES (
                        ?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?
                    )""",
                    (
                        playlist.id,
                        playlist.url,
                        playlist.name,
                        playlist.description,
                        playlist.owner.id,
                        playlist.owner.name,
                        playlist.owner.url,
                        playlist.save_count,
                        playlist.declared_item_count,
                        playlist.retrieved_item_count,
                        playlist.creation_date,
                        playlist.estimated_creation_date,
                        playlist.creation_date_method,
                        playlist.last_modified_at,
                        playlist.revision_id,
                        playlist.duration.total_duration_ms,
                        playlist.duration.total_duration_formatted,
                        cover.source_url,
                        int(cover.downloaded),
                        cover.local_path,
                        cover.content_type,
                        cover.size_bytes,
                        cover.sha256,
                        cover.warning,
                    ),
                )
                connection.executemany(
                    f"INSERT INTO items VALUES ({','.join('?' for _ in range(28))})",
                    [
                        (
                            item.position,
                            item.occurrence_uid,
                            item.id,
                            item.uri,
                            item.url,
                            item.item_type,
                            item.name,
                            json.dumps(item.creators, ensure_ascii=False),
                            item.collection.type,
                            item.collection.id,
                            item.collection.name,
                            item.collection.uri,
                            item.collection.url,
                            item.release_date,
                            item.release_date_precision,
                            item.duration_ms,
                            item.duration_formatted,
                            None if item.explicit is None else int(item.explicit),
                            item.isrc,
                            item.added_at,
                            item.added_at_utc,
                            item.added_by.id,
                            item.added_by.name,
                            item.added_by.url,
                            int(item.is_local),
                            item.availability_status,
                            item.availability_reason,
                            json.dumps(item.warnings, ensure_ascii=False),
                        )
                        for item in export.items
                    ],
                )
        finally:
            connection.close()
    return path
