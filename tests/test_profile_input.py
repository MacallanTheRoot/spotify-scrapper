from __future__ import annotations

import pytest

from spotify_public_exporter.errors import InvalidProfileInputError
from spotify_public_exporter.profile_input import parse_profile_reference


def test_profile_url_normalization_and_tracking_removal() -> None:
    result = parse_profile_reference(
        "https://open.spotify.com/user/legacy.user?si=x&utm_source=y#fragment"
    )
    assert result.user_id == "legacy.user"
    assert result.url == "https://open.spotify.com/user/legacy.user"


@pytest.mark.parametrize(
    "value",
    [
        "spotify:user:someone",
        "http://open.spotify.com/user/someone",
        "https://example.com/user/someone",
        "https://open.spotify.com/user/",
        "https://open.spotify.com/user/a/playlists",
        "https://open.spotify.com/user/..",
        "https://open.spotify.com/user/a%2Fb",
        "https://open.spotify.com/user/a%5Cb",
        "https://open.spotify.com/user/a%00b",
    ],
)
def test_unsafe_or_unsupported_profile_inputs_are_rejected(value: str) -> None:
    with pytest.raises(InvalidProfileInputError):
        parse_profile_reference(value)


def test_profile_ids_are_safe_path_segments_not_playlist_ids() -> None:
    assert parse_profile_reference("https://open.spotify.com/user/x").user_id == "x"
    assert parse_profile_reference("https://open.spotify.com/user/myplay.com").user_id == "myplay.com"
