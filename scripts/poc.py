#!/usr/bin/env python3
"""Live, minimal proof of concept for anonymous Spotify playlist extraction.

This intentionally captures Spotify's browser-generated request at runtime. It
does not implement token, TOTP, cookie, persisted-query, or client-token logic.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from playwright.sync_api import Browser, Page, Request, Response, sync_playwright


TEST_PLAYLIST = "https://open.spotify.com/playlist/4ANVDtJVtVMVc2Nk79VU1M"
SENSITIVE_HEADERS = frozenset({"authorization", "client-token", "cookie"})
REPLAY_HEADER_ALLOWLIST = frozenset(
    {
        "authorization",
        "client-token",
        "app-platform",
        "spotify-app-version",
        "content-type",
    }
)
SUPPORTED_IMAGES = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}


class PocError(RuntimeError):
    """Expected proof-of-concept failure."""


@dataclass(slots=True)
class CapturedTemplate:
    url: str
    payload: dict[str, Any]
    replay_headers: dict[str, str]
    sensitive_values: tuple[str, ...]
    initial_response: dict[str, Any]


class TemplateCapture:
    """Capture one playlist request and its response without logging secrets."""

    def __init__(self, playlist_uri: str) -> None:
        self.playlist_uri = playlist_uri
        self.template: CapturedTemplate | None = None
        self.error: str | None = None

    def on_request(self, request: Request) -> None:
        # Capture is completed from Response.request so there is no fragile
        # cross-callback object-identity correlation and no retained header dump.
        return

    def on_response(self, response: Response) -> None:
        request = response.request
        if self.template is not None or "api-partner.spotify.com/pathfinder/" not in request.url:
            return
        try:
            payload = json.loads(request.post_data or "{}")
            variables = payload.get("variables") or {}
            if variables.get("uri") != self.playlist_uri:
                return
            if payload.get("operationName") not in {"fetchPlaylist", "fetchPlaylistContents"}:
                return
            all_headers = request.all_headers()
            replay = {
                key: value
                for key, value in all_headers.items()
                if key.lower() in REPLAY_HEADER_ALLOWLIST
            }
            sensitive = tuple(
                value
                for key, value in all_headers.items()
                if key.lower() in SENSITIVE_HEADERS and value
            )
            body = response.json()
            if response.status != 200 or not isinstance(body, dict):
                raise PocError(f"captured playlist request returned HTTP {response.status}")
            self.template = CapturedTemplate(
                url=response.url,
                payload=payload,
                replay_headers=replay,
                sensitive_values=sensitive,
                initial_response=body,
            )
        except Exception as exc:  # Playwright callback boundary
            self.error = f"response capture failed: {type(exc).__name__}"


def playlist_id_from_url(value: str) -> str:
    match = re.fullmatch(r"https://open\.spotify\.com/playlist/([A-Za-z0-9]+)(?:[/?#].*)?", value)
    if not match:
        raise PocError("proof of concept requires a canonical Spotify playlist URL")
    return match.group(1)


def playlist_node(body: dict[str, Any]) -> dict[str, Any]:
    data = body.get("data")
    node = data.get("playlistV2") if isinstance(data, dict) else None
    if not isinstance(node, dict):
        raise PocError("Spotify response did not contain data.playlistV2")
    return node


def duration_ms(item: dict[str, Any]) -> int | None:
    data = ((item.get("itemV2") or {}).get("data") or {})
    for key in ("trackDuration", "episodeDuration", "localTrackDuration", "duration"):
        value = data.get(key)
        if isinstance(value, dict) and isinstance(value.get("totalMilliseconds"), int):
            return value["totalMilliseconds"]
    return None


def item_identity(item: dict[str, Any], position: int) -> tuple[Any, ...]:
    data_v2 = ((item.get("itemV2") or {}).get("data") or {})
    data_v3 = ((item.get("itemV3") or {}).get("data") or {})
    return position, item.get("uid"), data_v2.get("uri") or data_v3.get("uri")


def format_duration(milliseconds: int) -> str:
    seconds = milliseconds // 1000
    days, remainder = divmod(seconds, 86_400)
    hours, remainder = divmod(remainder, 3_600)
    minutes, secs = divmod(remainder, 60)
    clock = f"{hours:02d}:{minutes:02d}:{secs:02d}"
    return f"{days} days, {clock}" if days else clock


def choose_cover_source(node: dict[str, Any]) -> str | None:
    candidates: list[tuple[int, str]] = []
    for image in ((node.get("images") or {}).get("items") or []):
        for source in image.get("sources") or []:
            url = source.get("url")
            if not isinstance(url, str):
                continue
            width = source.get("width") or 0
            height = source.get("height") or 0
            candidates.append((int(width) * int(height), url))
    return max(candidates, default=(0, None), key=lambda value: value[0])[1]


def make_page_payload(template: CapturedTemplate, playlist_uri: str, offset: int, limit: int) -> dict[str, Any]:
    # JSON round-trip prevents mutation of the captured in-memory template.
    payload = json.loads(json.dumps(template.payload))
    variables = payload.setdefault("variables", {})
    variables["uri"] = playlist_uri
    variables["offset"] = offset
    variables["limit"] = limit
    return payload


def extract(page: Page, template: CapturedTemplate, playlist_uri: str) -> dict[str, Any]:
    first_node = playlist_node(template.initial_response)
    initial_revision = first_node.get("revisionId")
    name = first_node.get("name")
    cover_url = choose_cover_source(first_node)
    declared: int | None = None
    occurrences: list[dict[str, Any]] = []
    page_fingerprints: set[str] = set()
    missing_offsets: list[int] = []
    offset = 0
    limit = 50

    while declared is None or offset < declared:
        response = page.request.post(
            template.url,
            headers=template.replay_headers,
            data=make_page_payload(template, playlist_uri, offset, limit),
            timeout=30_000,
        )
        if response.status != 200:
            raise PocError(f"pagination request failed with HTTP {response.status}")
        node = playlist_node(response.json())
        content = node.get("content") or {}
        batch = content.get("items") or []
        page_total = content.get("totalCount")
        if not isinstance(page_total, int):
            raise PocError("paginated response omitted totalCount")
        if declared is None:
            declared = page_total
        elif page_total != declared:
            raise PocError("playlist item count changed during pagination")

        fingerprint = hashlib.sha256(
            json.dumps(
                [item_identity(item, offset + index) for index, item in enumerate(batch)],
                ensure_ascii=False,
                separators=(",", ":"),
            ).encode()
        ).hexdigest()
        if fingerprint in page_fingerprints and batch:
            raise PocError(f"repeated page detected at offset {offset}")
        page_fingerprints.add(fingerprint)
        if not batch and offset < declared:
            missing_offsets.append(offset)
            break

        for index, item in enumerate(batch):
            data_v2 = ((item.get("itemV2") or {}).get("data") or {})
            data_v3 = ((item.get("itemV3") or {}).get("data") or {})
            added_at = (item.get("addedAt") or {}).get("isoString")
            occurrences.append(
                {
                    "position": offset + index + 1,
                    "occurrence_uid": item.get("uid"),
                    "uri": data_v2.get("uri") or data_v3.get("uri"),
                    "item_type": data_v2.get("__typename") or "Unknown",
                    "name": data_v2.get("name"),
                    "added_at": added_at,
                    "duration_ms": duration_ms(item),
                }
            )
        offset += len(batch)

    # The captured operation may return revisionId; verify it after pagination.
    final_response = page.request.post(
        template.url,
        headers=template.replay_headers,
        data=make_page_payload(template, playlist_uri, 0, 1),
        timeout=30_000,
    )
    final_node = playlist_node(final_response.json())
    final_revision = final_node.get("revisionId")
    revision_consistent = (
        initial_revision == final_revision
        if initial_revision is not None and final_revision is not None
        else None
    )

    valid_added = []
    for item in occurrences:
        value = item["added_at"]
        if not value:
            continue
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            if parsed.tzinfo is not None:
                valid_added.append((parsed.astimezone(timezone.utc), value))
        except ValueError:
            pass
    earliest = min(valid_added, default=(None, None), key=lambda pair: pair[0])[1]
    durations = [item["duration_ms"] for item in occurrences if item["duration_ms"] is not None]
    total_ms = sum(durations)
    return {
        "source": {
            "platform": "spotify",
            "playlist_url": f"https://open.spotify.com/playlist/{playlist_uri.rsplit(':', 1)[-1]}",
            "retrieved_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "user_login_used": False,
            "spotify_oauth_used": False,
            "anonymous_session_credentials_used": True,
            "extraction_method": "anonymous_browser_runtime_request_capture",
        },
        "playlist": {
            "id": playlist_uri.rsplit(":", 1)[-1],
            "name": name,
            "declared_item_count": declared,
            "retrieved_item_count": len(occurrences),
            "total_duration_ms": total_ms,
            "total_duration_formatted": format_duration(total_ms),
            "items_with_duration": len(durations),
            "items_missing_duration": len(occurrences) - len(durations),
            "creation_date": None,
            "estimated_creation_date": earliest,
            "creation_date_method": "earliest_available_item_added_at" if earliest else None,
            "revision_id": initial_revision,
            "cover": {
                "source_url": cover_url,
                "download_requested": False,
                "downloaded": False,
                "local_path": None,
                "content_type": None,
                "size_bytes": None,
                "sha256": None,
                "warning": None,
            },
        },
        "items": occurrences,
        "completeness": {
            "expected_count": declared,
            "retrieved_count": len(occurrences),
            "parsed_count": len(occurrences),
            "failed_count": 0,
            "missing_count": max((declared or 0) - len(occurrences), 0),
            "repeated_page_detected": False,
            "missing_offsets": missing_offsets,
            "revision_consistent": revision_consistent,
            "is_complete": declared == len(occurrences) and not missing_offsets and revision_consistent is not False,
            "warnings": [],
        },
    }


class SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    def __init__(self, maximum: int = 5) -> None:
        super().__init__()
        self.maximum = maximum
        self.count = 0

    def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> Any:
        self.count += 1
        if self.count > self.maximum:
            raise PocError("cover redirect limit exceeded")
        absolute = urllib.parse.urljoin(req.full_url, newurl)
        if urllib.parse.urlsplit(absolute).scheme.lower() != "https":
            raise PocError("cover redirect target is not HTTPS")
        return super().redirect_request(req, fp, code, msg, headers, absolute)


def safe_stem(name: str | None, playlist_id: str) -> str:
    normalized = re.sub(r"[^A-Za-z0-9._-]+", "-", name or "playlist").strip(" .-_")
    normalized = normalized[:80] or "playlist"
    return f"{normalized}-{playlist_id}"


def unique_path(directory: Path, stem: str, suffix: str) -> Path:
    candidate = directory / f"{stem}{suffix}"
    counter = 2
    while candidate.exists():
        candidate = directory / f"{stem}-{counter}{suffix}"
        counter += 1
    return candidate


def download_cover(result: dict[str, Any], output_dir: Path, maximum_bytes: int, timeout: float) -> None:
    cover = result["playlist"]["cover"]
    cover["download_requested"] = True
    url = cover["source_url"]
    if not url:
        cover["warning"] = "playlist has no public cover URL"
        return
    if urllib.parse.urlsplit(url).scheme.lower() != "https":
        cover["warning"] = "cover URL is not HTTPS"
        return

    temp_path: Path | None = None
    try:
        opener = urllib.request.build_opener(SafeRedirectHandler())
        request = urllib.request.Request(url, headers={"User-Agent": "spotify-public-exporter-poc/0.1"})
        with opener.open(request, timeout=timeout) as response:
            final_url = response.geturl()
            if urllib.parse.urlsplit(final_url).scheme.lower() != "https":
                raise PocError("cover response URL is not HTTPS")
            content_type = response.headers.get_content_type().lower()
            suffix = SUPPORTED_IMAGES.get(content_type)
            if suffix is None:
                raise PocError(f"unsupported cover content type: {content_type}")
            declared_size = response.headers.get("Content-Length")
            if declared_size and int(declared_size) > maximum_bytes:
                raise PocError("cover exceeds configured maximum size")

            output_dir.mkdir(parents=True, exist_ok=True)
            target = unique_path(
                output_dir,
                safe_stem(result["playlist"]["name"], result["playlist"]["id"]),
                suffix,
            )
            digest = hashlib.sha256()
            size = 0
            fd, temp_name = tempfile.mkstemp(prefix=".cover-", suffix=".part", dir=output_dir)
            os.close(fd)
            temp_path = Path(temp_name)
            with temp_path.open("wb") as stream:
                while chunk := response.read(64 * 1024):
                    size += len(chunk)
                    if size > maximum_bytes:
                        raise PocError("cover exceeds configured maximum size")
                    digest.update(chunk)
                    stream.write(chunk)
            temp_path.replace(target)
            temp_path = None
            cover.update(
                downloaded=True,
                local_path=str(target),
                content_type=content_type,
                size_bytes=size,
                sha256=digest.hexdigest(),
            )
    except (OSError, ValueError, urllib.error.URLError, PocError) as exc:
        cover["warning"] = f"cover download failed: {exc}"
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)


def verify_no_credential_leak(text: str, sensitive_values: tuple[str, ...]) -> bool:
    lowered = text.lower()
    forbidden_names = ('"authorization"', '"client-token"', '"cookie"')
    return not any(value and value in text for value in sensitive_values) and not any(
        name in lowered for name in forbidden_names
    )


def run(args: argparse.Namespace) -> int:
    playlist_id = playlist_id_from_url(args.playlist_url)
    playlist_uri = f"spotify:playlist:{playlist_id}"
    output_dir = args.output.resolve()

    with sync_playwright() as playwright:
        browser: Browser = playwright.chromium.launch(headless=not args.headed)
        try:
            page = browser.new_page()
            capture = TemplateCapture(playlist_uri)
            page.on("request", capture.on_request)
            page.on("response", capture.on_response)
            page.goto(args.playlist_url, wait_until="domcontentloaded", timeout=60_000)
            for _ in range(30):
                if capture.template is not None or capture.error is not None:
                    break
                # The sync Playwright API dispatches response callbacks while it
                # processes Playwright operations, not while threading.Event waits.
                page.wait_for_timeout(1_000)
            if capture.template is None and capture.error is None:
                raise PocError("timed out waiting for Spotify playlist request capture")
            if capture.error:
                raise PocError(capture.error)
            if capture.template is None:
                raise PocError("no usable Spotify playlist request was captured")
            result = extract(page, capture.template, playlist_uri)
            if not result["completeness"]["is_complete"]:
                raise PocError("proof-of-concept extraction was incomplete")
            if args.download_cover:
                download_cover(result, output_dir, args.max_cover_bytes, args.timeout)

            output_dir.mkdir(parents=True, exist_ok=True)
            output_path = output_dir / f"{safe_stem(result['playlist']['name'], playlist_id)}.json"
            serialized = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
            if not verify_no_credential_leak(serialized, capture.template.sensitive_values):
                raise PocError("credential-leakage verification failed before output write")
            output_path.write_text(serialized, encoding="utf-8")
            artifact_text = output_path.read_text(encoding="utf-8")
            if not verify_no_credential_leak(artifact_text, capture.template.sensitive_values):
                output_path.unlink(missing_ok=True)
                raise PocError("credential-leakage verification failed after output write")

            cover = result["playlist"]["cover"]
            summary = {
                "playlist_name": result["playlist"]["name"],
                "declared_item_count": result["playlist"]["declared_item_count"],
                "retrieved_item_count": result["playlist"]["retrieved_item_count"],
                "total_duration": result["playlist"]["total_duration_formatted"],
                "total_duration_is_complete": result["playlist"]["items_missing_duration"] == 0,
                "items_with_duration": result["playlist"]["items_with_duration"],
                "items_missing_duration": result["playlist"]["items_missing_duration"],
                "earliest_valid_added_at": result["playlist"]["estimated_creation_date"],
                "estimated_creation_date": result["playlist"]["estimated_creation_date"],
                "cover_source_url": cover["source_url"],
                "cover_downloaded": cover["downloaded"],
                "cover_size_bytes": cover["size_bytes"],
                "cover_sha256": cover["sha256"],
                "cover_warning": cover["warning"],
                "credential_leakage_verification": "passed",
                "json_output": str(output_path),
            }
            print(json.dumps(summary, ensure_ascii=False, indent=2))
            return 0
        finally:
            browser.close()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("playlist_url", nargs="?", default=TEST_PLAYLIST)
    parser.add_argument("--output", type=Path, default=Path(".poc-output"))
    parser.add_argument("--headed", action="store_true")
    parser.add_argument("--download-cover", action="store_true")
    parser.add_argument("--max-cover-bytes", type=int, default=10 * 1024 * 1024)
    parser.add_argument("--timeout", type=float, default=20.0)
    return parser.parse_args()


if __name__ == "__main__":
    try:
        sys.exit(run(parse_args()))
    except (PocError, KeyboardInterrupt) as exc:
        print(f"proof of concept failed: {exc}", file=sys.stderr)
        sys.exit(1)
