"""Bounded, opt-in collection of publicly rendered follower identities."""

from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any

from playwright.sync_api import Error as PlaywrightError, Page, Response

from .profile_input import parse_profile_reference
from .profile_models import RelationshipCollection


@dataclass(frozen=True, slots=True)
class FollowerCollectionOptions:
    maximum_followers: int = 500
    maximum_scroll_iterations: int = 50
    maximum_elapsed_seconds: float = 30.0
    consecutive_no_growth_limit: int = 3
    scroll_wait_ms: int = 500

    def __post_init__(self) -> None:
        if self.maximum_followers <= 0:
            raise ValueError("maximum_followers must be positive")
        if self.maximum_scroll_iterations <= 0:
            raise ValueError("maximum_scroll_iterations must be positive")
        if self.maximum_elapsed_seconds <= 0:
            raise ValueError("maximum_elapsed_seconds must be positive")
        if self.consecutive_no_growth_limit <= 0:
            raise ValueError("consecutive_no_growth_limit must be positive")


def retry_after_seconds(value: str | None, now: datetime | None = None) -> int | None:
    """Parse Retry-After delta seconds or an HTTP date without guessing."""

    if value is None:
        return None
    if value.strip().isdigit():
        return max(0, int(value.strip()))
    try:
        target = parsedate_to_datetime(value)
    except (TypeError, ValueError, OverflowError):
        return None
    if target.tzinfo is None:
        target = target.replace(tzinfo=timezone.utc)
    current = now or datetime.now(timezone.utc)
    delta = (target.astimezone(timezone.utc) - current.astimezone(timezone.utc)).total_seconds()
    return max(0, int(delta + 0.999))


def normalize_follower_items(
    raw_items: list[dict[str, Any]], maximum: int
) -> tuple[list[dict[str, Any]], int, int]:
    """Preserve first rendered order while rejecting malformed and duplicate identities."""

    items: list[dict[str, Any]] = []
    seen: set[str] = set()
    duplicates = 0
    missing = 0
    for raw in raw_items:
        href = raw.get("url")
        if not isinstance(href, str):
            missing += 1
            continue
        try:
            reference = parse_profile_reference(href)
        except Exception:
            missing += 1
            continue
        if reference.user_id in seen:
            duplicates += 1
            continue
        seen.add(reference.user_id)
        items.append(
            {
                "position": len(items) + 1,
                "user_id": reference.user_id,
                "url": reference.url,
                "display_name": raw.get("display_name")
                if isinstance(raw.get("display_name"), str)
                else None,
            }
        )
        if len(items) >= maximum:
            break
    return items, duplicates, missing


def finalize_follower_collection(
    *,
    declared_count: int | None,
    raw_items: list[dict[str, Any]],
    maximum: int,
    route_valid: bool,
    issues: list[str] | None = None,
) -> RelationshipCollection:
    warnings = list(issues or [])
    items, duplicates, missing = normalize_follower_items(raw_items, maximum)
    if duplicates:
        warnings.append(f"Ignored {duplicates} duplicate follower user ID occurrence(s).")
    if missing:
        warnings.append(f"Ignored {missing} follower card(s) without a valid Spotify user URL.")
    if declared_count is not None and declared_count > maximum and len(items) >= maximum:
        warnings.append(
            f"Follower collection stopped at the configured --max-followers limit of {maximum}."
        )
    if declared_count is not None and len(items) != declared_count:
        warnings.append(
            f"Follower count mismatch: Spotify declared {declared_count}, but {len(items)} unique IDs were retrieved."
        )
    complete = (
        route_valid
        and declared_count is not None
        and len(items) == declared_count
        and not warnings
    )
    return RelationshipCollection(
        status="available" if complete else "partial",
        collection_requested=True,
        declared_count=declared_count,
        retrieved_count=len(items),
        is_complete=complete,
        items=items,
        warnings=warnings,
    )


def collect_public_followers(
    page: Page,
    profile_url: str,
    declared_count: int | None,
    options: FollowerCollectionOptions,
) -> RelationshipCollection:
    """Collect the dedicated public follower grid within conservative fixed bounds."""

    statuses: list[tuple[int, str | None]] = []

    def record_status(response: Response) -> None:
        if "/followers" not in response.url:
            return
        if response.status in {401, 403, 429}:
            statuses.append((response.status, response.headers.get("retry-after")))

    page.on("response", record_status)
    issues: list[str] = []
    try:
        response = page.goto(
            f"{profile_url}/followers", wait_until="domcontentloaded", timeout=60_000
        )
        if response is not None and response.status in {401, 403}:
            issues.append(f"Spotify denied anonymous follower access with HTTP {response.status}.")
        page.wait_for_timeout(750)
        if statuses and statuses[-1][0] == 429:
            delay = retry_after_seconds(statuses[-1][1])
            if delay is not None and delay <= 10:
                page.wait_for_timeout(delay * 1000)
                statuses.clear()
                page.reload(wait_until="domcontentloaded", timeout=60_000)
                page.wait_for_timeout(750)
            else:
                issues.append(
                    "Spotify rate-limited follower collection with HTTP 429; "
                    "Retry-After was absent, invalid, or exceeded the safe in-process wait bound."
                )
        if statuses:
            status = statuses[-1][0]
            if status == 429:
                issues.append("Spotify rate-limited follower collection with HTTP 429.")
            elif status in {401, 403}:
                issues.append(f"Spotify denied anonymous follower access with HTTP {status}.")

        body_text = page.locator("body").inner_text(timeout=5_000).casefold()
        if "captcha" in body_text or "challenge" in page.url.casefold():
            issues.append("Spotify presented a CAPTCHA; follower collection stopped without bypassing it.")
        if "log in to spotify" in body_text or "/login" in page.url.casefold():
            issues.append("Spotify presented a login wall; follower collection stopped.")
        if issues:
            return finalize_follower_collection(
                declared_count=declared_count,
                raw_items=[],
                maximum=options.maximum_followers,
                route_valid=False,
                issues=issues,
            )

        try:
            page.locator(
                'section[data-testid="component-shelf"] '
                '[data-testid="grid-container"] a[href*="/user/"]'
            ).first.wait_for(state="attached", timeout=12_000)
        except PlaywrightError:
            issues.append("The dedicated follower grid did not render within the bounded wait.")
        sections = page.locator('section[data-testid="component-shelf"]')
        valid_sections = []
        for section in sections.all():
            if section.locator('a[href*="/user/"]').count() and section.locator(
                '[role="grid"], [data-testid="grid-container"]'
            ).count():
                valid_sections.append(section)
        if len(valid_sections) != 1:
            issues.append(
                "The dedicated follower route did not contain exactly one structurally valid follower grid."
            )
            return finalize_follower_collection(
                declared_count=declared_count,
                raw_items=[],
                maximum=options.maximum_followers,
                route_valid=False,
                issues=issues,
            )
        section = valid_sections[0]
        started = time.monotonic()
        previous_unique = -1
        stalled = 0
        raw_items: list[dict[str, Any]] = []
        for _ in range(options.maximum_scroll_iterations):
            raw_items = section.locator('a[href*="/user/"]').evaluate_all(
                "els => els.map(e => ({url: e.href, display_name: "
                "((e.querySelector('[data-encore-id=\"type\"]') || e).textContent || '').trim() || null}))"
            )
            normalized, _, _ = normalize_follower_items(raw_items, options.maximum_followers)
            count = len(normalized)
            if declared_count is not None and count >= declared_count:
                break
            if count >= options.maximum_followers:
                break
            if time.monotonic() - started >= options.maximum_elapsed_seconds:
                issues.append("Follower collection stopped at the maximum elapsed-time bound.")
                break
            if count == previous_unique:
                stalled += 1
                if stalled >= options.consecutive_no_growth_limit:
                    issues.append("Follower collection stopped after repeated scrolls produced no growth.")
                    break
            else:
                previous_unique = count
                stalled = 0
            section.evaluate("element => element.scrollIntoView({block: 'end'})")
            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            page.wait_for_timeout(options.scroll_wait_ms)
        else:
            issues.append("Follower collection stopped at the maximum scroll-iteration bound.")
        return finalize_follower_collection(
            declared_count=declared_count,
            raw_items=raw_items,
            maximum=options.maximum_followers,
            route_valid=True,
            issues=issues,
        )
    except PlaywrightError as exc:
        return finalize_follower_collection(
            declared_count=declared_count,
            raw_items=[],
            maximum=options.maximum_followers,
            route_valid=False,
            issues=[f"Follower route failed: {type(exc).__name__}."],
        )
    finally:
        page.remove_listener("response", record_status)
