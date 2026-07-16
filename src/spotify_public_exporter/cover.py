"""Security-hardened, optional public playlist-cover download."""

from __future__ import annotations

import hashlib
import os
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, BinaryIO, Callable

from .errors import CoverDownloadError
from .filenames import playlist_stem, unique_path
from .models import PlaylistExport


SUPPORTED_CONTENT_TYPES = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}
URL_SUFFIXES = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}


@dataclass(frozen=True, slots=True)
class CoverDownloadOptions:
    maximum_bytes: int = 10 * 1024 * 1024
    timeout_seconds: float = 20.0
    redirect_limit: int = 5

    def __post_init__(self) -> None:
        if self.maximum_bytes <= 0:
            raise ValueError("maximum_bytes must be positive")
        if self.timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")
        if self.redirect_limit < 0:
            raise ValueError("redirect_limit cannot be negative")


class HttpsOnlyRedirectHandler(urllib.request.HTTPRedirectHandler):
    def __init__(self, maximum: int) -> None:
        super().__init__()
        self.maximum = maximum
        self.count = 0

    def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> Any:
        self.count += 1
        if self.count > self.maximum:
            raise CoverDownloadError("redirect limit exceeded")
        target = urllib.parse.urljoin(req.full_url, newurl)
        if urllib.parse.urlsplit(target).scheme.lower() != "https":
            raise CoverDownloadError("redirect to a non-HTTPS URL was rejected")
        return super().redirect_request(req, fp, code, msg, headers, target)


def _extension(url: str, content_type: str) -> str:
    url_suffix = Path(urllib.parse.urlsplit(url).path).suffix.lower()
    if url_suffix in URL_SUFFIXES and URL_SUFFIXES[url_suffix] == content_type:
        return ".jpg" if url_suffix == ".jpeg" else url_suffix
    return SUPPORTED_CONTENT_TYPES[content_type]


def _download(
    url: str,
    destination_dir: Path,
    stem: str,
    options: CoverDownloadOptions,
    opener: Any,
) -> tuple[Path, str, int, str]:
    if urllib.parse.urlsplit(url).scheme.lower() != "https":
        raise CoverDownloadError("cover URL is not HTTPS")
    # This independent request intentionally carries no Spotify cookies,
    # Authorization header, client-token, referer, or browser session values.
    request = urllib.request.Request(
        url,
        method="GET",
        headers={"Accept": "image/jpeg,image/png,image/webp", "User-Agent": "spotify-public-exporter/0.1"},
    )
    temp_path: Path | None = None
    try:
        with opener.open(request, timeout=options.timeout_seconds) as response:
            if urllib.parse.urlsplit(response.geturl()).scheme.lower() != "https":
                raise CoverDownloadError("final cover response URL is not HTTPS")
            content_type = response.headers.get_content_type().lower()
            if content_type not in SUPPORTED_CONTENT_TYPES:
                raise CoverDownloadError(f"unsupported cover content type: {content_type}")
            content_length = response.headers.get("Content-Length")
            if content_length:
                try:
                    if int(content_length) > options.maximum_bytes:
                        raise CoverDownloadError("cover exceeds the configured maximum file size")
                except ValueError as exc:
                    raise CoverDownloadError("cover Content-Length was invalid") from exc
            destination_dir.mkdir(parents=True, exist_ok=True)
            target = unique_path(destination_dir, stem, _extension(response.geturl(), content_type))
            fd, temporary = tempfile.mkstemp(prefix=".spotify-cover-", suffix=".part", dir=destination_dir)
            os.close(fd)
            temp_path = Path(temporary)
            size = 0
            digest = hashlib.sha256()
            with temp_path.open("wb") as output:
                while chunk := response.read(64 * 1024):
                    size += len(chunk)
                    if size > options.maximum_bytes:
                        raise CoverDownloadError("cover exceeds the configured maximum file size")
                    digest.update(chunk)
                    output.write(chunk)
            temp_path.replace(target)
            temp_path = None
            return target, content_type, size, digest.hexdigest()
    except CoverDownloadError:
        raise
    except (OSError, ValueError, urllib.error.URLError) as exc:
        raise CoverDownloadError(f"cover request failed: {type(exc).__name__}: {exc}") from exc
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)


def download_playlist_cover(
    export: PlaylistExport,
    output_dir: Path,
    options: CoverDownloadOptions | None = None,
    *,
    opener: Any | None = None,
) -> None:
    """Attempt the optional cover download without failing playlist extraction."""

    options = options or CoverDownloadOptions()
    cover = export.playlist.cover
    cover.download_requested = True
    if not cover.source_url:
        cover.warning = "Playlist has no public cover URL."
        return
    actual_opener = opener or urllib.request.build_opener(HttpsOnlyRedirectHandler(options.redirect_limit))
    try:
        path, content_type, size, digest = _download(
            cover.source_url,
            output_dir,
            playlist_stem(export.playlist.name, export.playlist.id),
            options,
            actual_opener,
        )
        cover.downloaded = True
        cover.local_path = str(path)
        cover.content_type = content_type
        cover.size_bytes = size
        cover.sha256 = digest
        cover.warning = None
    except CoverDownloadError as exc:
        cover.downloaded = False
        cover.warning = str(exc)

