from __future__ import annotations

import csv
from pathlib import Path

from spotify_public_exporter.exporters.csv_exporter import HEADERS, safe_cell, write_csv
from spotify_public_exporter.extractor import PaginationState, _build_export
from spotify_public_exporter.filenames import sanitize_filename
from spotify_public_exporter.input import parse_playlist_reference
from spotify_public_exporter.parser import parse_page


def test_csv_formula_injection_prevention() -> None:
    for prefix in ("=", "+", "-", "@"):
        assert safe_cell(prefix + "COMMAND").startswith("'")
    assert safe_cell("normal") == "normal"


def test_filename_sanitization() -> None:
    assert sanitize_filename("../../ bad:name?* ") == "bad-name"
    assert sanitize_filename("...") == "playlist"


def test_csv_headers_distinguish_estimated_creation_date(tmp_path: Path, item_fixture: list[dict]) -> None:
    reference = parse_playlist_reference("spotify:playlist:4ANVDtJVtVMVc2Nk79VU1M")
    node = {"name": "=Fixture", "revisionId": "rev", "content": {}, "images": {"items": []}}
    items = parse_page(item_fixture[:1], 0).items
    result = _build_export(reference, node, PaginationState(expected_count=1, items=items, observed_revisions={"rev"}), "ZZ")
    path = write_csv(result, tmp_path / "out.csv")
    with path.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert "estimated_creation_date" in HEADERS
    assert "creation_date" not in HEADERS
    assert rows[0]["exact_creation_date"] == ""
    assert rows[0]["estimated_creation_date"] == "2024-01-02T03:04:05Z"
    assert rows[0]["playlist_name"].startswith("'")
