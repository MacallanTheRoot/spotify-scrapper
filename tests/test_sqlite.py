import json
import sqlite3
from pathlib import Path

from spotify_public_exporter.exporters.sqlite_exporter import write_sqlite
from spotify_public_exporter.extractor import PaginationState, _build_export
from spotify_public_exporter.input import parse_playlist_reference
from spotify_public_exporter.parser import parse_page


def test_sqlite_preserves_duplicate_occurrences(tmp_path: Path, item_fixture: list[dict]) -> None:
    reference = parse_playlist_reference("spotify:playlist:4ANVDtJVtVMVc2Nk79VU1M")
    node = {"name": "Fixture", "revisionId": "rev", "content": {}, "images": {"items": []}}
    items = parse_page(item_fixture[:2], 0).items
    result = _build_export(
        reference,
        node,
        PaginationState(expected_count=2, items=items, observed_revisions={"rev"}),
        "ZZ",
    )
    path = write_sqlite(result, tmp_path / "out.sqlite3")
    with sqlite3.connect(path) as connection:
        rows = connection.execute(
            "SELECT position, occurrence_uid, item_id FROM items ORDER BY position"
        ).fetchall()
        source = json.loads(
            connection.execute("SELECT value_json FROM metadata WHERE key='source'").fetchone()[0]
        )
        exact_date = connection.execute("SELECT exact_creation_date FROM playlist").fetchone()[0]
    assert rows[0][2] == rows[1][2]
    assert rows[0][:2] == (1, "occurrence-1")
    assert rows[1][:2] == (2, "occurrence-2")
    assert source["user_login_used"] is False
    assert exact_date is None

