from __future__ import annotations

import hashlib
from email.message import Message
from pathlib import Path
from typing import Any
from urllib.request import Request

from spotify_public_exporter.profile_discovery import parse_profile_state
from spotify_public_exporter.profile_image import (
    ProfileImageDownloadOptions,
    download_profile_image,
)
from spotify_public_exporter.profile_input import parse_profile_reference


class FakeResponse:
    def __init__(
        self,
        body: bytes,
        content_type: str = "image/jpeg",
        url: str = "https://i.scdn.co/avatar.jpg",
        content_length: str | None = None,
    ) -> None:
        self.body = body
        self.offset = 0
        self.url = url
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
        if self.offset >= len(self.body):
            return b""
        end = len(self.body) if size < 0 else min(self.offset + size, len(self.body))
        value = self.body[self.offset:end]
        self.offset = end
        return value


class FakeOpener:
    def __init__(self, response: FakeResponse | Exception) -> None:
        self.response = response
        self.request: Request | None = None

    def open(self, request: Request, timeout: float) -> FakeResponse:
        self.request = request
        if isinstance(self.response, Exception):
            raise self.response
        return self.response


def discovery():
    user_id = "profile.user"
    state = {
        "entities": {
            "items": {
                f"spotify:user:{user_id}": {
                    "__typename": "User",
                    "id": user_id,
                    "uri": f"spotify:user:{user_id}",
                    "name": "Profile",
                    "avatar": {
                        "sources": [
                            {"url": "https://i.scdn.co/avatar", "width": 300, "height": 300}
                        ]
                    },
                    "publicPlaylistsV2": {"items": [], "totalCount": 0},
                }
            }
        }
    }
    return parse_profile_state(
        state, parse_profile_reference(f"https://open.spotify.com/user/{user_id}")
    )


def test_profile_image_download_disabled_by_default() -> None:
    assert discovery().profile.image.download_requested is False


def test_successful_profile_image_is_portable_credential_free_and_hashed(tmp_path: Path) -> None:
    result = discovery()
    body = b"synthetic jpeg"
    opener = FakeOpener(FakeResponse(body))
    download_profile_image(result, tmp_path, opener=opener)
    image = result.profile.image
    assert image.download_requested and image.downloaded
    assert image.local_path == "profiles/profile.user/profile-image.jpg"
    assert image.content_type == "image/jpeg"
    assert image.size_bytes == len(body)
    assert image.sha256 == hashlib.sha256(body).hexdigest()
    assert (tmp_path / (image.local_path or "")).read_bytes() == body
    assert opener.request is not None
    headers = {name.lower() for name, _ in opener.request.header_items()}
    assert headers.isdisjoint({"authorization", "client-token", "cookie"})


def test_unsupported_profile_image_content_type_is_nonfatal(tmp_path: Path) -> None:
    result = discovery()
    download_profile_image(
        result, tmp_path, opener=FakeOpener(FakeResponse(b"svg", "image/svg+xml"))
    )
    assert result.discovery.is_complete
    assert result.profile.image.downloaded is False
    assert "unsupported profile image content type" in (result.profile.image.warning or "")


def test_oversized_profile_image_is_nonfatal(tmp_path: Path) -> None:
    result = discovery()
    download_profile_image(
        result,
        tmp_path,
        ProfileImageDownloadOptions(maximum_bytes=4),
        opener=FakeOpener(FakeResponse(b"12345")),
    )
    assert result.profile.image.downloaded is False
    assert not list(tmp_path.rglob("*.part"))


def test_profile_image_timeout_is_nonfatal(tmp_path: Path) -> None:
    result = discovery()
    download_profile_image(result, tmp_path, opener=FakeOpener(TimeoutError("timed out")))
    assert result.discovery.is_complete
    assert result.profile.image.downloaded is False
    assert "request failed" in (result.profile.image.warning or "")


def test_final_http_downgrade_is_rejected(tmp_path: Path) -> None:
    result = discovery()
    download_profile_image(
        result,
        tmp_path,
        opener=FakeOpener(FakeResponse(b"bad", url="http://evil.example/avatar.jpg")),
    )
    assert result.profile.image.downloaded is False
    assert "not HTTPS" in (result.profile.image.warning or "")


def test_profile_id_is_sanitized_for_image_directory(tmp_path: Path) -> None:
    result = discovery()
    result.profile.user_id = "CON"
    download_profile_image(result, tmp_path, opener=FakeOpener(FakeResponse(b"image")))
    assert (result.profile.image.local_path or "").startswith("profiles/_CON/")
