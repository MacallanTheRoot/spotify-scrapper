from spotify_public_exporter.parser import parse_page


def test_duplicate_tracks_are_distinct_occurrences(item_fixture: list[dict]) -> None:
    result = parse_page(item_fixture[:2], 0)
    assert len(result.items) == 2
    assert result.items[0].id == result.items[1].id
    assert result.items[0].occurrence_uid != result.items[1].occurrence_uid
    assert [item.position for item in result.items] == [1, 2]


def test_removed_or_unavailable_is_not_claimed_removed(item_fixture: list[dict]) -> None:
    item = parse_page([item_fixture[2]], 2).items[0]
    assert item.item_type == "unavailable"
    assert item.availability_status == "metadata_not_found"
    assert "removal cannot be inferred" in item.warnings[0]


def test_podcast_episode(item_fixture: list[dict]) -> None:
    item = parse_page([item_fixture[3]], 0).items[0]
    assert item.item_type == "episode"
    assert item.collection.type == "show"
    assert item.release_date_precision == "MINUTE"
    assert item.availability_status == "restricted"


def test_local_track(item_fixture: list[dict]) -> None:
    item = parse_page([item_fixture[4]], 0).items[0]
    assert item.item_type == "local_track"
    assert item.id is None
    assert item.url is None
    assert item.explicit is None
    assert item.is_local is True


def test_missing_added_at_and_restricted_track(item_fixture: list[dict]) -> None:
    item = parse_page([item_fixture[1]], 0).items[0]
    assert item.added_at is None
    assert item.added_at_utc is None
    assert item.availability_status == "restricted"
    assert item.availability_reason == "COUNTRY_RESTRICTED"


def test_missing_duration() -> None:
    raw = {"itemV2": {"__typename": "TrackResponseWrapper", "data": {"__typename": "Track"}}}
    item = parse_page([raw], 0).items[0]
    assert item.duration_ms is None
    assert item.duration_formatted is None

