from __future__ import annotations

import hashlib
from email.message import Message
from pathlib import Path
from typing import Any
from urllib.request import Request

import pytest

from spotify_public_exporter.cover import (
    CoverDownloadOptions,
    HttpsOnlyRedirectHandler,
    download_playlist_cover,
)
from spotify_public_exporter.errors import CoverDownloadError
from spotify_public_exporter.extractor import PaginationState, _build_export
from spotify_public_exporter.input import parse_playlist_reference


class FakeResponse:
    def __init__(
        self,
        body: bytes,
        content_type: str = "image/png",
        url: str = "https://images.example/cover.png",
        content_length: str | None = None,
        fail_after_first_read: bool = False,
    ) -> None:
        self.body = body
        self.url = url
        self.offset = 0
        self.reads = 0
        self.fail_after_first_read = fail_after_first_read
        self.headers = Message()
        self.headers["Content-Type"] = content_type
        if content_length is not None:
            self.headers["Content-Length"] = content_length

    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(self, *args: Any) -> None:
        return None

    def geturl(self) -> str:
        return self.url

    def read(self, size: int = -1) -> bytes:
        self.reads += 1
        if self.fail_after_first_read and self.reads > 1:
            raise OSError("interrupted")
        if self.offset >= len(self.body):
            return b""
        end = len(self.body) if size < 0 else min(self.offset + size, len(self.body))
        chunk = self.body[self.offset:end]
        self.offset = end
        return chunk


class FakeOpener:
    def __init__(self, response: FakeResponse | Exception) -> None:
        self.response = response
        self.request: Request | None = None
        self.timeout: float | None = None

    def open(self, request: Request, timeout: float) -> FakeResponse:
        self.request = request
        self.timeout = timeout
        if isinstance(self.response, Exception):
            raise self.response
        return self.response


def make_export(name: str = "Fixture Playlist", cover_url: str | None = "https://images.example/cover.png"):
    reference = parse_playlist_reference("spotify:playlist:4ANVDtJVtVMVc2Nk79VU1M")
    images = {"items": [{"sources": [{"url": cover_url, "width": 640, "height": 640}]}]} if cover_url else {"items": []}
    node = {
        "name": name,
        "revisionId": "rev",
        "content": {"items": [], "totalCount": 0},
        "ownerV2": None,
        "images": images,
    }
    state = PaginationState(expected_count=0, observed_revisions={"rev"})
    return _build_export(reference, node, state, "ZZ")


def test_cover_download_disabled_by_default() -> None:
    export = make_export()
    assert export.playlist.cover.download_requested is False
    assert export.playlist.cover.downloaded is False


def test_successful_cover_download_and_sha256(tmp_path: Path) -> None:
    body = b"synthetic png bytes"
    opener = FakeOpener(FakeResponse(body))
    export = make_export()
    download_playlist_cover(export, tmp_path, opener=opener)
    cover = export.playlist.cover
    assert cover.downloaded is True
    assert cover.size_bytes == len(body)
    assert cover.sha256 == hashlib.sha256(body).hexdigest()
    assert Path(cover.local_path or "").read_bytes() == body
    assert opener.request is not None
    request_headers = {key.lower() for key, _ in opener.request.header_items()}
    assert request_headers.isdisjoint({"authorization", "client-token", "cookie"})


def test_missing_cover_url(tmp_path: Path) -> None:
    export = make_export(cover_url=None)
    download_playlist_cover(export, tmp_path)
    assert export.playlist.cover.downloaded is False
    assert "no public cover URL" in (export.playlist.cover.warning or "")


def test_unsupported_content_type(tmp_path: Path) -> None:
    export = make_export()
    download_playlist_cover(export, tmp_path, opener=FakeOpener(FakeResponse(b"svg", "image/svg+xml")))
    assert export.playlist.cover.downloaded is False
    assert "unsupported cover content type" in (export.playlist.cover.warning or "")


def test_oversized_image_from_content_length(tmp_path: Path) -> None:
    export = make_export()
    response = FakeResponse(b"small", content_length="999")
    download_playlist_cover(
        export,
        tmp_path,
        CoverDownloadOptions(maximum_bytes=10),
        opener=FakeOpener(response),
    )
    assert "maximum file size" in (export.playlist.cover.warning or "")


def test_oversized_stream_without_content_length(tmp_path: Path) -> None:
    export = make_export()
    download_playlist_cover(
        export,
        tmp_path,
        CoverDownloadOptions(maximum_bytes=4),
        opener=FakeOpener(FakeResponse(b"12345")),
    )
    assert export.playlist.cover.downloaded is False
    assert not list(tmp_path.glob("*.part"))


def test_timeout_is_nonfatal(tmp_path: Path) -> None:
    export = make_export()
    download_playlist_cover(export, tmp_path, opener=FakeOpener(TimeoutError("timed out")))
    assert export.completeness.is_complete is True
    assert export.playlist.cover.downloaded is False
    assert "cover request failed" in (export.playlist.cover.warning or "")


def test_redirect_to_non_https_is_rejected() -> None:
    handler = HttpsOnlyRedirectHandler(5)
    request = Request("https://images.example/cover")
    with pytest.raises(CoverDownloadError, match="non-HTTPS"):
        handler.redirect_request(request, None, 302, "Found", {}, "http://evil.example/cover")


def test_invalid_filename_characters_are_sanitized(tmp_path: Path) -> None:
    export = make_export("../../bad:name?*")
    download_playlist_cover(export, tmp_path, opener=FakeOpener(FakeResponse(b"image")))
    path = Path(export.playlist.cover.local_path or "")
    assert path.parent == tmp_path
    assert ".." not in path.name
    assert ":" not in path.name


def test_duplicate_filename_handling(tmp_path: Path) -> None:
    first = make_export()
    second = make_export()
    download_playlist_cover(first, tmp_path, opener=FakeOpener(FakeResponse(b"one")))
    download_playlist_cover(second, tmp_path, opener=FakeOpener(FakeResponse(b"two")))
    assert first.playlist.cover.local_path != second.playlist.cover.local_path
    assert Path(second.playlist.cover.local_path or "").stem.endswith("-2")


def test_partial_download_is_removed_and_nonfatal(tmp_path: Path) -> None:
    export = make_export()
    body = b"x" * (70 * 1024)
    response = FakeResponse(body, fail_after_first_read=True)
    download_playlist_cover(export, tmp_path, opener=FakeOpener(response))
    assert export.completeness.is_complete is True
    assert export.playlist.cover.downloaded is False
    assert not list(tmp_path.glob("*.part"))


def test_final_non_https_response_is_rejected(tmp_path: Path) -> None:
    export = make_export()
    response = FakeResponse(b"image", url="http://evil.example/final.png")
    download_playlist_cover(export, tmp_path, opener=FakeOpener(response))
    assert "final cover response URL is not HTTPS" in (export.playlist.cover.warning or "")

