"""Anonymous Playwright-based Spotify public playlist extraction."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from email.utils import parsedate_to_datetime
from typing import Any

from playwright.sync_api import APIResponse, Error as PlaywrightError, Page, sync_playwright

from .capture import PlaylistRequestCapture, RuntimeRequestTemplate
from .embedded import decode_base64_json
from .errors import (
    BrowserStartupError,
    PlaylistUnavailableError,
    RateLimitedError,
    RequestCaptureError,
    SpotifyResponseError,
)
from .input import PlaylistReference, parse_playlist_reference
from .models import (
    Completeness,
    CoverMetadata,
    DurationSummary,
    PlaylistExport,
    PlaylistMetadata,
    PublicUser,
    SourceInfo,
)
from .parser import parse_page, public_user
from .time_utils import format_duration, now_utc_iso, parse_utc_iso


@dataclass(slots=True)
class ExtractionOptions:
    headed: bool = False
    navigation_timeout_ms: int = 60_000
    request_timeout_ms: int = 30_000
    page_size: int = 50
    max_request_attempts: int = 3
    retry_base_seconds: float = 0.5


@dataclass(slots=True)
class PaginationState:
    expected_count: int | None = None
    items: list[Any] = field(default_factory=list)
    retrieved_occurrences: int = 0
    failures: int = 0
    warnings: list[str] = field(default_factory=list)
    missing_offsets: list[int] = field(default_factory=list)
    fingerprints: set[str] = field(default_factory=set)
    repeated_page: bool = False
    changed: bool = False
    observed_revisions: set[str] = field(default_factory=set)


def _playlist_node(body: dict[str, Any]) -> dict[str, Any]:
    errors = body.get("errors")
    if errors:
        message = "Spotify returned a GraphQL error"
        if isinstance(errors, list) and errors and isinstance(errors[0], dict):
            message = str(errors[0].get("message") or message)
        raise SpotifyResponseError(message)
    data = body.get("data")
    node = data.get("playlistV2") if isinstance(data, dict) else None
    if not isinstance(node, dict) or node.get("__typename") in {"NotFound", "Unauthorized"}:
        raise PlaylistUnavailableError(
            "Playlist is unavailable, private, missing, or requires authentication in this market"
        )
    if not isinstance(node.get("content"), dict):
        raise SpotifyResponseError("Spotify playlist response omitted content")
    return node


def _cover_url(node: dict[str, Any]) -> str | None:
    candidates: list[tuple[int, str]] = []
    for image in ((node.get("images") or {}).get("items") or []):
        if not isinstance(image, dict):
            continue
        for source in image.get("sources") or []:
            if not isinstance(source, dict) or not isinstance(source.get("url"), str):
                continue
            width = source.get("width")
            height = source.get("height")
            area = width * height if isinstance(width, int) and isinstance(height, int) else 0
            candidates.append((area, source["url"]))
    return max(candidates, key=lambda item: item[0], default=(0, None))[1]


def _market(page: Page) -> str | None:
    try:
        encoded = page.locator("#appServerConfig").text_content(timeout=2_000)
        if not encoded:
            return None
        config = decode_base64_json(encoded)
        market = config.get("market")
        return market if isinstance(market, str) else None
    except (ValueError, SpotifyResponseError, PlaywrightError):
        return None


def _retry_after(response: APIResponse) -> float | None:
    value = response.headers.get("retry-after")
    if not value:
        return None
    try:
        return max(float(value), 0.0)
    except ValueError:
        try:
            from datetime import datetime, timezone

            target = parsedate_to_datetime(value)
            return max((target - datetime.now(timezone.utc)).total_seconds(), 0.0)
        except (TypeError, ValueError, OverflowError):
            return None


def _request_json(
    page: Page,
    template: RuntimeRequestTemplate,
    reference: PlaylistReference,
    offset: int,
    limit: int,
    options: ExtractionOptions,
) -> dict[str, Any]:
    for attempt in range(options.max_request_attempts):
        try:
            response = page.request.post(
                template.url,
                headers=template.headers,
                data=template.payload_for(playlist_uri=reference.uri, offset=offset, limit=limit),
                timeout=options.request_timeout_ms,
            )
        except PlaywrightError as exc:
            if attempt + 1 >= options.max_request_attempts:
                raise SpotifyResponseError(f"Spotify request failed: {type(exc).__name__}") from exc
            page.wait_for_timeout(int(options.retry_base_seconds * (2**attempt) * 1000))
            continue
        if response.status == 429:
            if attempt + 1 >= options.max_request_attempts:
                raise RateLimitedError("Spotify rate limit persisted after retry handling")
            delay = _retry_after(response)
            if delay is None:
                delay = options.retry_base_seconds * (2**attempt)
            page.wait_for_timeout(int(min(delay, 60.0) * 1000))
            continue
        if 500 <= response.status < 600:
            if attempt + 1 >= options.max_request_attempts:
                raise SpotifyResponseError(f"Spotify returned HTTP {response.status}")
            page.wait_for_timeout(int(options.retry_base_seconds * (2**attempt) * 1000))
            continue
        if response.status in {401, 403}:
            raise PlaylistUnavailableError(
                f"Spotify anonymous playlist request was denied with HTTP {response.status}"
            )
        if response.status != 200:
            raise SpotifyResponseError(f"Spotify returned non-retryable HTTP {response.status}")
        body = response.json()
        if not isinstance(body, dict):
            raise SpotifyResponseError("Spotify returned a non-object JSON response")
        return body
    raise SpotifyResponseError("Spotify request attempts were exhausted")


def _fingerprint(raw_items: list[Any]) -> str:
    identities = []
    for raw in raw_items:
        if not isinstance(raw, dict):
            identities.append(None)
            continue
        data_v2 = ((raw.get("itemV2") or {}).get("data") or {})
        data_v3 = ((raw.get("itemV3") or {}).get("data") or {})
        identities.append((raw.get("uid"), data_v2.get("uri") or data_v3.get("uri")))
    return hashlib.sha256(
        json.dumps(identities, ensure_ascii=False, separators=(",", ":")).encode()
    ).hexdigest()


def _paginate(
    page: Page,
    template: RuntimeRequestTemplate,
    reference: PlaylistReference,
    initial_node: dict[str, Any],
    options: ExtractionOptions,
) -> PaginationState:
    state = PaginationState()
    initial_revision = initial_node.get("revisionId")
    if isinstance(initial_revision, str):
        state.observed_revisions.add(initial_revision)
    offset = 0
    while state.expected_count is None or offset < state.expected_count:
        body = _request_json(page, template, reference, offset, options.page_size, options)
        node = _playlist_node(body)
        revision = node.get("revisionId")
        if isinstance(revision, str):
            state.observed_revisions.add(revision)
        content = node["content"]
        raw_items = content.get("items")
        total = content.get("totalCount")
        paging = content.get("pagingInfo") or {}
        if not isinstance(raw_items, list) or not isinstance(total, int):
            raise SpotifyResponseError("Spotify page omitted items or totalCount")
        if state.expected_count is None:
            state.expected_count = total
        elif total != state.expected_count:
            state.changed = True
            state.warnings.append(
                f"Declared item count changed from {state.expected_count} to {total} during pagination."
            )
        returned_offset = paging.get("offset")
        if returned_offset is not None and returned_offset != offset:
            state.missing_offsets.append(offset)
            state.warnings.append(
                f"Requested offset {offset}, but Spotify labeled the page offset {returned_offset}."
            )
            break
        fingerprint = _fingerprint(raw_items)
        if raw_items and fingerprint in state.fingerprints:
            state.repeated_page = True
            state.missing_offsets.append(offset)
            state.warnings.append(f"Repeated page detected at offset {offset}.")
            break
        state.fingerprints.add(fingerprint)
        if not raw_items:
            if offset < (state.expected_count or 0):
                state.missing_offsets.append(offset)
                state.warnings.append(f"Spotify returned an empty page at offset {offset}.")
            break
        parsed = parse_page(raw_items, offset)
        state.retrieved_occurrences += len(raw_items)
        state.items.extend(parsed.items)
        state.failures += parsed.failures
        state.warnings.extend(parsed.warnings)
        offset += len(raw_items)
    return state


def _build_export(
    reference: PlaylistReference,
    node: dict[str, Any],
    state: PaginationState,
    market: str | None,
) -> PlaylistExport:
    revision = node.get("revisionId") if isinstance(node.get("revisionId"), str) else None
    revision_consistent = len(state.observed_revisions) == 1 if state.observed_revisions else None
    if state.changed:
        revision_consistent = False
    counts = {key: 0 for key in ("track", "episode", "local_track", "unavailable", "unknown")}
    for item in state.items:
        counts[item.item_type] += 1
    # Spotify can expose duration_ms=0 as a placeholder when item metadata is
    # restricted or unavailable. No currently supported playlist item type is
    # explicitly documented here as permitting a legitimate zero duration, so
    # only positive values are valid inputs to the derived duration summary.
    durations = [
        item.duration_ms
        for item in state.items
        if item.duration_ms is not None and item.duration_ms > 0
    ]
    total_ms = sum(durations)
    valid_added = [
        (parsed, item.added_at)
        for item in state.items
        if (parsed := parse_utc_iso(item.added_at)) is not None
    ]
    earliest = min(valid_added, default=(None, None), key=lambda pair: pair[0])[1]
    expected = state.expected_count
    parsed_count = len(state.items)
    retrieved = state.retrieved_occurrences or (parsed_count + state.failures)
    missing = max((expected or 0) - retrieved, 0)
    is_complete = (
        expected == retrieved
        and state.failures == 0
        and not state.missing_offsets
        and not state.repeated_page
        and revision_consistent is not False
    )
    warnings = list(state.warnings)
    if revision_consistent is None:
        warnings.append("Spotify did not expose a revision identifier on every response.")
    if earliest:
        warnings.append(
            "estimated_creation_date is the earliest available item added_at, not the exact playlist creation date."
        )
    playlist_warnings = [
        "Exact playlist creation date is not publicly exposed; creation_date is null.",
        "Playlist last-modification timestamp is not publicly exposed; last_modified_at is null.",
        "ISRC is not exposed by the public playlist response and is null for every item.",
    ]
    owner = public_user(node.get("ownerV2"))
    return PlaylistExport(
        source=SourceInfo(
            playlist_url=reference.url,
            retrieved_at=now_utc_iso(),
            market=market,
        ),
        playlist=PlaylistMetadata(
            id=reference.id,
            url=reference.url,
            name=node.get("name"),
            description=node.get("description"),
            owner=owner,
            cover=CoverMetadata(source_url=_cover_url(node)),
            save_count=node.get("followers") if isinstance(node.get("followers"), int) else None,
            declared_item_count=expected,
            retrieved_item_count=retrieved,
            music_track_count=counts["track"],
            episode_count=counts["episode"],
            local_track_count=counts["local_track"],
            unavailable_item_count=counts["unavailable"],
            other_item_count=counts["unknown"],
            revision_id=revision,
            duration=DurationSummary(
                total_duration_ms=total_ms,
                total_duration_seconds=total_ms // 1000,
                total_duration_formatted=format_duration(total_ms),
                items_with_duration=len(durations),
                items_missing_duration=retrieved - len(durations),
                is_complete=len(durations) == retrieved,
            ),
            estimated_creation_date=earliest,
            creation_date_method="earliest_available_item_added_at" if earliest else None,
            warnings=playlist_warnings,
        ),
        items=state.items,
        completeness=Completeness(
            expected_count=expected,
            retrieved_count=retrieved,
            parsed_count=parsed_count,
            failed_count=state.failures,
            missing_count=missing,
            repeated_page_detected=state.repeated_page,
            missing_offsets=state.missing_offsets,
            revision_consistent=revision_consistent,
            is_complete=is_complete,
            warnings=warnings,
        ),
    )


def _extract_once(page: Page, reference: PlaylistReference, options: ExtractionOptions) -> PlaylistExport:
    capture = PlaylistRequestCapture(reference.uri)
    page.on("response", capture.on_response)
    try:
        response = page.goto(
            reference.url,
            wait_until="domcontentloaded",
            timeout=options.navigation_timeout_ms,
        )
        if response is not None and response.status in {401, 403, 404}:
            raise PlaylistUnavailableError(f"Spotify page returned HTTP {response.status}")
        template = capture.wait(page)
        initial_node = _playlist_node(template.initial_response)
        state = _paginate(page, template, reference, initial_node, options)
        # Request one final item to observe the post-pagination revision.
        final_node = _playlist_node(_request_json(page, template, reference, 0, 1, options))
        final_revision = final_node.get("revisionId")
        if isinstance(final_revision, str):
            state.observed_revisions.add(final_revision)
        return _build_export(reference, initial_node, state, _market(page))
    finally:
        page.remove_listener("response", capture.on_response)


def _extract_with_browser(
    browser: Any,
    reference: PlaylistReference,
    options: ExtractionOptions,
) -> PlaylistExport:
    last_result: PlaylistExport | None = None
    for attempt in range(2):
        context = browser.new_context()
        try:
            result = _extract_once(context.new_page(), reference, options)
        finally:
            context.close()
        last_result = result
        if result.completeness.revision_consistent is not False:
            return result
        if attempt == 0:
            continue
        result.completeness.warnings.append(
            "Playlist changed during both extraction attempts; this is an inconsistent snapshot."
        )
        result.completeness.is_complete = False
        return result
    assert last_result is not None
    return last_result


def extract_playlist(value: str, options: ExtractionOptions | None = None) -> PlaylistExport:
    """Extract a public playlist, retrying the entire snapshot once on mutation."""

    reference = parse_playlist_reference(value)
    options = options or ExtractionOptions()
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=not options.headed)
            try:
                return _extract_with_browser(browser, reference, options)
            finally:
                browser.close()
    except RequestCaptureError:
        raise
    except PlaywrightError as exc:
        raise BrowserStartupError(
            "Playwright/Chromium failed. Run 'python -m playwright install chromium' "
            "with this Python interpreter and retry."
        ) from exc
