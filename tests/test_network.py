from __future__ import annotations

from typing import Any

import pytest
from playwright.sync_api import Error as PlaywrightError

from spotify_public_exporter.capture import RuntimeRequestTemplate
from spotify_public_exporter.errors import RateLimitedError, SpotifyResponseError
from spotify_public_exporter.extractor import ExtractionOptions, _playlist_node, _request_json
from spotify_public_exporter.input import parse_playlist_reference


REFERENCE = parse_playlist_reference("spotify:playlist:4ANVDtJVtVMVc2Nk79VU1M")
TEMPLATE = RuntimeRequestTemplate(
    url="https://api-partner.spotify.com/pathfinder/v2/query",
    payload={"variables": {}, "operationName": "fetchPlaylist", "extensions": {"persistedQuery": {}}},
    headers={"authorization": "memory-only", "client-token": "memory-only"},
    initial_response={},
)


class FakeResponse:
    def __init__(self, status: int, body: dict | None = None, headers: dict | None = None) -> None:
        self.status = status
        self._body = body or {}
        self.headers = headers or {}

    def json(self) -> dict:
        return self._body


class FakeRequestContext:
    def __init__(self, results: list[Any]) -> None:
        self.results = iter(results)
        self.calls = 0

    def post(self, *args: Any, **kwargs: Any) -> FakeResponse:
        self.calls += 1
        result = next(self.results)
        if isinstance(result, Exception):
            raise result
        return result


class FakePage:
    def __init__(self, results: list[Any]) -> None:
        self.request = FakeRequestContext(results)
        self.waits: list[int] = []

    def wait_for_timeout(self, milliseconds: int) -> None:
        self.waits.append(milliseconds)


def test_network_timeout_retry_behavior() -> None:
    page = FakePage([PlaywrightError("timeout"), FakeResponse(200, {"ok": True})])
    result = _request_json(page, TEMPLATE, REFERENCE, 0, 50, ExtractionOptions())
    assert result == {"ok": True}
    assert page.request.calls == 2
    assert page.waits == [500]


def test_retry_after_is_respected() -> None:
    page = FakePage([FakeResponse(429, headers={"retry-after": "2"}), FakeResponse(200, {"ok": True})])
    _request_json(page, TEMPLATE, REFERENCE, 0, 50, ExtractionOptions())
    assert page.waits == [2000]


def test_persistent_rate_limit_fails_explicitly() -> None:
    page = FakePage([FakeResponse(429), FakeResponse(429), FakeResponse(429)])
    with pytest.raises(RateLimitedError):
        _request_json(page, TEMPLATE, REFERENCE, 0, 50, ExtractionOptions())


def test_response_structure_change_fails_explicitly() -> None:
    with pytest.raises(SpotifyResponseError, match="omitted content"):
        _playlist_node({"data": {"playlistV2": {"__typename": "Playlist"}}})

