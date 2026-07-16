from __future__ import annotations

import pytest

from spotify_public_exporter.profile_followers import (
    FollowerCollectionOptions,
    finalize_follower_collection,
    normalize_follower_items,
    retry_after_seconds,
)
from datetime import datetime, timezone


def cards(*ids: str) -> list[dict[str, str]]:
    return [
        {"url": f"https://open.spotify.com/user/{user_id}", "display_name": f"User {index}"}
        for index, user_id in enumerate(ids, 1)
    ]


def test_exact_declared_follower_count_is_complete() -> None:
    result = finalize_follower_collection(
        declared_count=2, raw_items=cards("one", "two"), maximum=100, route_valid=True
    )
    assert result.status == "available"
    assert result.collection_requested is True
    assert result.retrieved_count == 2
    assert result.is_complete is True


def test_maximum_follower_limit_is_partial() -> None:
    result = finalize_follower_collection(
        declared_count=3, raw_items=cards("one", "two", "three"), maximum=2, route_valid=True
    )
    assert result.retrieved_count == 2
    assert result.is_complete is False
    assert any("--max-followers" in warning for warning in result.warnings)


def test_duplicate_follower_ids_preserve_first_order_and_prevent_completeness() -> None:
    result = finalize_follower_collection(
        declared_count=2,
        raw_items=cards("one", "one", "two"),
        maximum=100,
        route_valid=True,
    )
    assert [item["user_id"] for item in result.items] == ["one", "two"]
    assert result.is_complete is False
    assert any("duplicate" in warning for warning in result.warnings)


def test_missing_card_and_count_mismatch_are_reported() -> None:
    result = finalize_follower_collection(
        declared_count=2,
        raw_items=[{"display_name": "missing"}, *cards("one")],
        maximum=100,
        route_valid=True,
    )
    assert result.is_complete is False
    assert any("without a valid" in warning for warning in result.warnings)
    assert any("count mismatch" in warning for warning in result.warnings)


@pytest.mark.parametrize(
    "issue",
    [
        "Follower collection stopped after repeated scrolls produced no growth.",
        "Spotify presented a CAPTCHA; follower collection stopped without bypassing it.",
        "Spotify presented a login wall; follower collection stopped.",
        "Spotify denied anonymous follower access with HTTP 401.",
        "Spotify denied anonymous follower access with HTTP 403.",
        "Spotify rate-limited follower collection with HTTP 429.",
    ],
)
def test_bound_or_access_conditions_are_partial(issue: str) -> None:
    result = finalize_follower_collection(
        declared_count=1,
        raw_items=cards("one"),
        maximum=100,
        route_valid=True,
        issues=[issue],
    )
    assert result.status == "partial"
    assert result.is_complete is False


def test_invalid_max_followers_is_rejected() -> None:
    with pytest.raises(ValueError, match="positive"):
        FollowerCollectionOptions(maximum_followers=0)


def test_normalization_does_not_accept_non_spotify_user_links() -> None:
    items, _, missing = normalize_follower_items(
        [{"url": "https://example.com/user/not-spotify"}], 100
    )
    assert items == []
    assert missing == 1


def test_retry_after_supports_seconds_and_http_date_without_guessing() -> None:
    now = datetime(2026, 7, 16, 12, 0, 0, tzinfo=timezone.utc)
    assert retry_after_seconds("7", now) == 7
    assert retry_after_seconds("Thu, 16 Jul 2026 12:00:09 GMT", now) == 9
    assert retry_after_seconds("invalid", now) is None
