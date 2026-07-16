from spotify_public_exporter.extractor import PaginationState, _build_export
from spotify_public_exporter.input import parse_playlist_reference
from spotify_public_exporter.parser import parse_page


REFERENCE = parse_playlist_reference("spotify:playlist:4ANVDtJVtVMVc2Nk79VU1M")


def node(revision: str = "fixture-revision") -> dict:
    return {
        "__typename": "Playlist",
        "name": "Fixture Playlist",
        "description": "Synthetic fixture",
        "followers": 12,
        "revisionId": revision,
        "ownerV2": {"data": {"name": "Fixture Owner", "uri": "spotify:user:fixture"}},
        "images": {"items": []},
        "content": {"items": [], "totalCount": 0},
    }


def test_empty_playlist() -> None:
    state = PaginationState(expected_count=0, observed_revisions={"fixture-revision"})
    result = _build_export(REFERENCE, node(), state, "ZZ")
    assert result.completeness.is_complete is True
    assert result.playlist.duration.total_duration_ms == 0
    assert result.playlist.estimated_creation_date is None


def test_single_item_playlist_and_total_duration(item_fixture: list[dict]) -> None:
    items = parse_page(item_fixture[:1], 0).items
    state = PaginationState(expected_count=1, items=items, observed_revisions={"fixture-revision"})
    result = _build_export(REFERENCE, node(), state, "ZZ")
    assert result.playlist.duration.total_duration_ms == 123456
    assert result.playlist.duration.total_duration_seconds == 123
    assert result.playlist.estimated_creation_date == "2024-01-02T03:04:05Z"
    assert result.playlist.creation_date is None
    assert result.playlist.creation_date_method == "earliest_available_item_added_at"


def test_estimated_creation_uses_earliest_valid_added_date(item_fixture: list[dict]) -> None:
    items = parse_page(item_fixture, 0).items
    state = PaginationState(expected_count=5, items=items, observed_revisions={"fixture-revision"})
    result = _build_export(REFERENCE, node(), state, "ZZ")
    assert result.playlist.estimated_creation_date == "2020-01-01T00:00:00Z"
    assert result.playlist.creation_date is None


def test_missing_duration_marks_duration_incomplete(item_fixture: list[dict]) -> None:
    raw = {"itemV2": {"__typename": "TrackResponseWrapper", "data": {"__typename": "Track"}}}
    items = parse_page([item_fixture[0], raw], 0).items
    state = PaginationState(expected_count=2, items=items, observed_revisions={"fixture-revision"})
    result = _build_export(REFERENCE, node(), state, "ZZ")
    assert result.playlist.duration.items_missing_duration == 1
    assert result.playlist.duration.is_complete is False


def test_restricted_zero_duration_counts_as_missing(item_fixture: list[dict]) -> None:
    item = parse_page(item_fixture[:1], 0).items[0].model_copy(
        update={
            "duration_ms": 0,
            "duration_formatted": "00:00:00",
            "availability_status": "restricted",
            "availability_reason": "COUNTRY_RESTRICTED",
        }
    )
    state = PaginationState(expected_count=1, items=[item], observed_revisions={"fixture-revision"})
    result = _build_export(REFERENCE, node(), state, "ZZ")
    assert result.playlist.duration.total_duration_ms == 0
    assert result.playlist.duration.items_with_duration == 0
    assert result.playlist.duration.items_missing_duration == 1
    assert result.playlist.duration.is_complete is False


def test_multiple_restricted_zero_durations_are_all_missing(item_fixture: list[dict]) -> None:
    positive = parse_page(item_fixture[:1], 0).items[0]
    restricted = [
        positive.model_copy(
            update={
                "position": position,
                "duration_ms": 0,
                "duration_formatted": "00:00:00",
                "availability_status": "restricted",
                "availability_reason": "COUNTRY_RESTRICTED",
            }
        )
        for position in (2, 3)
    ]
    state = PaginationState(
        expected_count=3,
        items=[positive, *restricted],
        observed_revisions={"fixture-revision"},
    )
    result = _build_export(REFERENCE, node(), state, "ZZ")
    assert result.playlist.duration.total_duration_ms == positive.duration_ms
    assert result.playlist.duration.items_with_duration == 1
    assert result.playlist.duration.items_missing_duration == 2
    assert result.playlist.duration.is_complete is False


def test_normal_positive_duration_remains_valid(item_fixture: list[dict]) -> None:
    item = parse_page(item_fixture[:1], 0).items[0]
    state = PaginationState(expected_count=1, items=[item], observed_revisions={"fixture-revision"})
    result = _build_export(REFERENCE, node(), state, "ZZ")
    assert result.playlist.duration.items_with_duration == 1
    assert result.playlist.duration.items_missing_duration == 0
    assert result.playlist.duration.is_complete is True


def test_partial_extraction_reporting(item_fixture: list[dict]) -> None:
    items = parse_page(item_fixture[:2], 0).items
    state = PaginationState(
        expected_count=5,
        items=items,
        failures=1,
        missing_offsets=[3],
        observed_revisions={"one", "two"},
    )
    result = _build_export(REFERENCE, node("one"), state, "ZZ")
    assert result.completeness.is_complete is False
    assert result.completeness.retrieved_count == 3
    assert result.completeness.parsed_count == 2
    assert result.completeness.failed_count == 1
    assert result.completeness.missing_count == 2
    assert result.completeness.revision_consistent is False
