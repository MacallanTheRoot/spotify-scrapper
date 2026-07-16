"""Optional credential-free download of the selected public profile image."""

from __future__ import annotations

import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .cover import CoverDownloadOptions, HttpsOnlyRedirectHandler, _download
from .errors import CoverDownloadError
from .filenames import sanitize_filename
from .profile_models import ProfileDiscovery


@dataclass(frozen=True, slots=True)
class ProfileImageDownloadOptions:
    maximum_bytes: int = 10 * 1024 * 1024
    timeout_seconds: float = 20.0
    redirect_limit: int = 5

    def as_transport_options(self) -> CoverDownloadOptions:
        return CoverDownloadOptions(
            maximum_bytes=self.maximum_bytes,
            timeout_seconds=self.timeout_seconds,
            redirect_limit=self.redirect_limit,
        )


def download_profile_image(
    discovery: ProfileDiscovery,
    output_root: Path,
    options: ProfileImageDownloadOptions | None = None,
    *,
    opener: Any | None = None,
) -> None:
    """Attempt one public image download without changing discovery success semantics."""

    image = discovery.profile.image
    image.download_requested = True
    if not image.selected_source_url:
        image.warning = "Profile has no selected public image URL."
        return
    options = options or ProfileImageDownloadOptions()
    transport_options = options.as_transport_options()
    actual_opener = opener or urllib.request.build_opener(
        HttpsOnlyRedirectHandler(transport_options.redirect_limit)
    )
    profile_dir = (
        output_root.resolve()
        / "profiles"
        / sanitize_filename(discovery.profile.user_id, "unknown-profile", 100)
    )
    try:
        path, content_type, size, digest = _download(
            image.selected_source_url,
            profile_dir,
            "profile-image",
            transport_options,
            actual_opener,
        )
        image.downloaded = True
        image.local_path = path.resolve().relative_to(output_root.resolve()).as_posix()
        image.content_type = content_type
        image.size_bytes = size
        image.sha256 = digest
        image.warning = None
        for source in image.sources:
            if source.url == image.selected_source_url:
                source.content_type = content_type
    except (CoverDownloadError, OSError, ValueError) as exc:
        image.downloaded = False
        image.warning = str(exc).replace("cover", "profile image")
