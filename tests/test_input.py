import pytest

from spotify_public_exporter.errors import InvalidPlaylistInputError
from spotify_public_exporter.input import parse_playlist_reference


PLAYLIST_ID = "4ANVDtJVtVMVc2Nk79VU1M"


def test_playlist_url_parsing() -> None:
    result = parse_playlist_reference(f"https://open.spotify.com/playlist/{PLAYLIST_ID}?si=ignored")
    assert result.id == PLAYLIST_ID
    assert result.url == f"https://open.spotify.com/playlist/{PLAYLIST_ID}"


def test_spotify_uri_parsing() -> None:
    result = parse_playlist_reference(f"spotify:playlist:{PLAYLIST_ID}")
    assert result.uri == f"spotify:playlist:{PLAYLIST_ID}"


@pytest.mark.parametrize(
    "value",
    [
        "https://open.spotify.com/track/AAAAAAAAAAAAAAAAAAAAAA",
        "http://open.spotify.com/playlist/4ANVDtJVtVMVc2Nk79VU1M",
        "https://evil.example/playlist/4ANVDtJVtVMVc2Nk79VU1M",
        "spotify:album:AAAAAAAAAAAAAAAAAAAAAA",
        "not a url",
    ],
)
def test_invalid_url_rejection(value: str) -> None:
    with pytest.raises(InvalidPlaylistInputError):
        parse_playlist_reference(value)

