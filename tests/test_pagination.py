from __future__ import annotations

from typing import Any

import pytest

import spotify_public_exporter.extractor as extractor
from spotify_public_exporter.capture import RuntimeRequestTemplate
from spotify_public_exporter.extractor import ExtractionOptions, _paginate
from spotify_public_exporter.input import parse_playlist_reference


REFERENCE = parse_playlist_reference("spotify:playlist:4ANVDtJVtVMVc2Nk79VU1M")
TEMPLATE = RuntimeRequestTemplate("https://example.invalid", {}, {}, {})


def raw_item(uid: str) -> dict[str, Any]:
    return {
        "uid": uid,
        "itemV2": {
            "__typename": "TrackResponseWrapper",
            "data": {
                "__typename": "Track",
                "uri": "spotify:track:AAAAAAAAAAAAAAAAAAAAAA",
                "name": "Repeated catalogue track",
                "trackDuration": {"totalMilliseconds": 1000},
                "playability": {"playable": True},
            },
        },
    }


def response(items: list[dict], total: int, offset: int, revision: str = "rev") -> dict:
    return {
        "data": {
            "playlistV2": {
                "__typename": "Playlist",
                "revisionId": revision,
                "content": {
                    "items": items,
                    "totalCount": total,
                    "pagingInfo": {"offset": offset, "limit": len(items)},
                },
            }
        }
    }


def test_pagination_preserves_duplicates(monkeypatch: pytest.MonkeyPatch) -> None:
    pages = {0: response([raw_item("one"), raw_item("two")], 3, 0), 2: response([raw_item("three")], 3, 2)}
    monkeypatch.setattr(extractor, "_request_json", lambda page, template, ref, offset, limit, options: pages[offset])
    state = _paginate(object(), TEMPLATE, REFERENCE, {"revisionId": "rev"}, ExtractionOptions(page_size=2))
    assert len(state.items) == 3
    assert [item.occurrence_uid for item in state.items] == ["one", "two", "three"]
    assert [item.position for item in state.items] == [1, 2, 3]


def test_repeated_page_detection(monkeypatch: pytest.MonkeyPatch) -> None:
    same = [raw_item("one"), raw_item("two")]
    pages = {0: response(same, 4, 0), 2: response(same, 4, 2)}
    monkeypatch.setattr(extractor, "_request_json", lambda page, template, ref, offset, limit, options: pages[offset])
    state = _paginate(object(), TEMPLATE, REFERENCE, {"revisionId": "rev"}, ExtractionOptions(page_size=2))
    assert state.repeated_page is True
    assert state.missing_offsets == [2]


def test_missing_offset_detection(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        extractor,
        "_request_json",
        lambda *args: response([raw_item("one")], 2, 99),
    )
    state = _paginate(object(), TEMPLATE, REFERENCE, {"revisionId": "rev"}, ExtractionOptions())
    assert state.missing_offsets == [0]
    assert not state.items


def test_very_large_playlist(monkeypatch: pytest.MonkeyPatch) -> None:
    total = 1000
    def fetch(page: object, template: object, ref: object, offset: int, limit: int, options: object) -> dict:
        count = min(limit, total - offset)
        return response([raw_item(f"uid-{index}") for index in range(offset, offset + count)], total, offset)
    monkeypatch.setattr(extractor, "_request_json", fetch)
    state = _paginate(object(), TEMPLATE, REFERENCE, {"revisionId": "rev"}, ExtractionOptions(page_size=50))
    assert len(state.items) == total
    assert state.repeated_page is False


def test_item_count_change_is_inconsistent(monkeypatch: pytest.MonkeyPatch) -> None:
    pages = {0: response([raw_item("one")], 2, 0), 1: response([raw_item("two")], 3, 1)}
    monkeypatch.setattr(extractor, "_request_json", lambda page, template, ref, offset, limit, options: pages[offset])
    state = _paginate(object(), TEMPLATE, REFERENCE, {"revisionId": "rev"}, ExtractionOptions(page_size=1))
    assert state.changed is True

