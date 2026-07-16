"""Unauthenticated public-profile playlist discovery."""

from __future__ import annotations

import html as html_module
import re
from dataclasses import dataclass
from typing import Any

from playwright.sync_api import APIRequestContext, Error as PlaywrightError, Page, sync_playwright

from .embedded import decode_base64_json
from .errors import (
    BrowserStartupError,
    InvalidPlaylistInputError,
    ProfileDiscoveryError,
    SpotifyResponseError,
)
from .input import parse_playlist_reference
from .profile_input import ProfileReference, parse_profile_reference
from .profile_followers import FollowerCollectionOptions, collect_public_followers
from .profile_metadata import (
    apply_header_counts,
    initialize_relationships,
    matching_user_entity,
    profile_info_from_entity,
    update_profile_relationships,
)
from .profile_models import (
    DiscoveredPlaylist,
    DiscoverySummary,
    ProfileDiscovery,
    ProfileSourceInfo,
)
from .time_utils import now_utc_iso


_INITIAL_STATE = re.compile(
    r"<script[^>]+id=[\"']initialState[\"'][^>]*>([^<]+)</script>", re.IGNORECASE
)


@dataclass(frozen=True, slots=True)
class ProfileDiscoveryOptions:
    headed: bool = False
    navigation_timeout_ms: int = 60_000
    rendered_wait_ms: int = 12_000
    enrich_owners: bool = True
    include_followers: bool = False
    maximum_followers: int = 500
    follower_max_scroll_iterations: int = 50
    follower_max_elapsed_seconds: float = 30.0
    follower_no_growth_limit: int = 3

    def __post_init__(self) -> None:
        FollowerCollectionOptions(
            maximum_followers=self.maximum_followers,
            maximum_scroll_iterations=self.follower_max_scroll_iterations,
            maximum_elapsed_seconds=self.follower_max_elapsed_seconds,
            consecutive_no_growth_limit=self.follower_no_growth_limit,
        )


def embedded_state_from_html(document: str) -> dict[str, Any]:
    match = _INITIAL_STATE.search(document)
    if not match:
        raise ProfileDiscoveryError("Spotify profile page omitted embedded initialState")
    return decode_base64_json(html_module.unescape(match.group(1).strip()))


def parse_profile_state(state: dict[str, Any], reference: ProfileReference) -> ProfileDiscovery:
    entity = matching_user_entity(state, reference.user_id)
    if not isinstance(entity, dict) or entity.get("__typename") != "User":
        raise ProfileDiscoveryError("Spotify embedded state did not contain the requested public user")
    public = entity.get("publicPlaylistsV2")
    if not isinstance(public, dict) or not isinstance(public.get("items"), list):
        raise ProfileDiscoveryError("Spotify profile omitted the publicPlaylistsV2 structure")
    declared = public.get("totalCount")
    if not isinstance(declared, int) or declared < 0:
        declared = None
    playlists: list[DiscoveredPlaylist] = []
    seen: set[str] = set()
    warnings: list[str] = []
    for wrapper in public["items"]:
        data = wrapper.get("data") if isinstance(wrapper, dict) else None
        uri = data.get("uri") if isinstance(data, dict) else None
        if not isinstance(uri, str):
            warnings.append("A publicPlaylistsV2 item omitted a playlist URI.")
            continue
        try:
            playlist = parse_playlist_reference(uri)
        except InvalidPlaylistInputError:
            warnings.append("A publicPlaylistsV2 item contained an invalid playlist URI.")
            continue
        if playlist.id in seen:
            warnings.append(f"Duplicate publicPlaylistsV2 playlist ID ignored: {playlist.id}")
            continue
        seen.add(playlist.id)
        playlists.append(
            DiscoveredPlaylist(
                position=len(playlists) + 1,
                playlist_id=playlist.id,
                playlist_name=data.get("name") if isinstance(data.get("name"), str) else None,
                playlist_url=playlist.url,
                profile_user_id=reference.user_id,
            )
        )
    complete = declared is not None and len(playlists) == declared
    if declared is None:
        warnings.append("Spotify did not expose a declared public playlist count.")
    session = state.get("session")
    product = session.get("product") if isinstance(session, dict) else None
    market = product.get("country") if isinstance(product, dict) else None
    result = ProfileDiscovery(
        source=ProfileSourceInfo(
            retrieved_at=now_utc_iso(), market=market if isinstance(market, str) else None
        ),
        profile=profile_info_from_entity(entity, reference.user_id, reference.url, declared),
        discovery=DiscoverySummary(
            declared_playlist_count=declared,
            discovered_playlist_count=len(playlists),
            is_complete=complete,
            status="complete" if complete else "partial",
            warnings=warnings,
        ),
        playlists=playlists,
    )
    result.relationships = initialize_relationships(result)
    update_profile_relationships(result)
    return result


def expand_from_rendered_sections(
    discovery: ProfileDiscovery,
    sections: list[list[tuple[str, str | None]]],
) -> ProfileDiscovery:
    """Accept exactly one rendered section whose ordered ID prefix matches structured data."""

    structured_ids = [item.playlist_id for item in discovery.playlists]
    declared = discovery.discovery.declared_playlist_count
    candidates: list[list[tuple[str, str | None]]] = []
    for section in sections:
        normalized: list[tuple[str, str | None]] = []
        for value, name in section:
            try:
                ref = parse_playlist_reference(value)
            except InvalidPlaylistInputError:
                continue
            normalized.append((ref.id, name))
        ids = [item[0] for item in normalized]
        if ids[: len(structured_ids)] == structured_ids:
            candidates.append(normalized)
    if len(candidates) != 1:
        discovery.discovery.warnings.append(
            "Rendered show-all expansion was rejected because no unique grid matched the structured playlist prefix."
        )
        return discovery
    selected = candidates[0]
    seen = set(structured_ids)
    for playlist_id, name in selected[len(structured_ids) :]:
        if playlist_id in seen:
            discovery.discovery.warnings.append(
                f"Duplicate rendered playlist card ignored: {playlist_id}"
            )
            continue
        if declared is not None and len(discovery.playlists) >= declared:
            discovery.discovery.warnings.append(
                "Rendered grid contained more unique playlists than publicPlaylistsV2.totalCount; extras were ignored."
            )
            break
        seen.add(playlist_id)
        discovery.playlists.append(
            DiscoveredPlaylist(
                position=len(discovery.playlists) + 1,
                playlist_id=playlist_id,
                playlist_name=name,
                playlist_url=f"https://open.spotify.com/playlist/{playlist_id}",
                profile_user_id=discovery.profile.user_id,
            )
        )
    count = len(discovery.playlists)
    discovery.discovery.discovered_playlist_count = count
    complete = declared is not None and count == declared
    discovery.discovery.is_complete = complete
    discovery.discovery.status = "complete" if complete else "partial"
    if declared is not None and count < declared:
        discovery.discovery.warnings.append(
            f"Rendered show-all grid yielded {count} unique playlists, fewer than declared {declared}."
        )
    update_profile_relationships(discovery)
    return discovery


def _profile_header_texts(page: Page, timeout_ms: int) -> list[str]:
    """Return text only from the smallest rendered ancestor containing the profile title and counts."""

    try:
        title = page.locator('[data-testid="entityTitle"]').first
        title.wait_for(state="visible", timeout=timeout_ms)
        values = title.evaluate(
            """element => {
                let node = element;
                while (node && node !== document.body) {
                    const text = (node.innerText || '').trim();
                    if (/Followers/i.test(text) && /Following/i.test(text)) {
                        return Array.from(node.querySelectorAll('span'))
                            .map(item => (item.textContent || '').trim())
                            .filter(Boolean);
                    }
                    node = node.parentElement;
                }
                return [];
            }"""
        )
        return [str(value) for value in values]
    except PlaywrightError:
        return []


def _document_html(page: Page, url: str, timeout: int) -> str:
    response = page.goto(url, wait_until="domcontentloaded", timeout=timeout)
    if response is None:
        raise ProfileDiscoveryError("Spotify profile navigation returned no document response")
    if response.status in {401, 403, 404}:
        raise ProfileDiscoveryError(f"Spotify profile page returned HTTP {response.status}")
    if response.status != 200:
        raise ProfileDiscoveryError(f"Spotify profile page returned HTTP {response.status}")
    try:
        return response.body().decode("utf-8")
    except (UnicodeDecodeError, PlaywrightError) as exc:
        raise ProfileDiscoveryError("Spotify profile document was not readable UTF-8 HTML") from exc


def _public_embedded_html(request: APIRequestContext, url: str, timeout: int) -> str:
    """Request Spotify's public SSR document without copying browser credential headers."""

    response = request.get(
        url,
        headers={"User-Agent": "spotify-public-exporter/0.1"},
        timeout=timeout,
    )
    if response.status in {401, 403, 404}:
        raise ProfileDiscoveryError(f"Spotify public page returned HTTP {response.status}")
    if response.status != 200:
        raise ProfileDiscoveryError(f"Spotify public page returned HTTP {response.status}")
    try:
        return response.body().decode("utf-8")
    except (UnicodeDecodeError, PlaywrightError) as exc:
        raise ProfileDiscoveryError("Spotify public page was not readable UTF-8 HTML") from exc


def _rendered_sections(
    page: Page, timeout_ms: int, declared_count: int | None = None
) -> list[list[tuple[str, str | None]]]:
    try:
        page.locator('section[data-testid="component-shelf"]').first.wait_for(
            state="attached", timeout=timeout_ms
        )
    except PlaywrightError:
        return []
    previous_count = -1
    stable_rounds = 0
    for _ in range(50):
        count = page.locator(
            'section[data-testid="component-shelf"] a[href*="/playlist/"]'
        ).count()
        if declared_count is not None and count >= declared_count:
            break
        if count == previous_count:
            stable_rounds += 1
            if stable_rounds >= 3:
                break
        else:
            stable_rounds = 0
            previous_count = count
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        page.wait_for_timeout(500)
    sections: list[list[tuple[str, str | None]]] = []
    for section in page.locator('section[data-testid="component-shelf"]').all():
        values = section.locator('a[href*="/playlist/"]').evaluate_all(
            "els => els.map(e => [e.href, (e.textContent || '').trim() || null])"
        )
        sections.append([(str(value[0]), value[1]) for value in values if len(value) == 2])
    return sections


def _owner_from_playlist_state(state: dict[str, Any], playlist_id: str) -> str | None:
    entities = state.get("entities")
    items = entities.get("items") if isinstance(entities, dict) else None
    node = items.get(f"spotify:playlist:{playlist_id}") if isinstance(items, dict) else None
    owner = node.get("ownerV2") if isinstance(node, dict) else None
    data = owner.get("data") if isinstance(owner, dict) and isinstance(owner.get("data"), dict) else owner
    uri = data.get("uri") if isinstance(data, dict) else None
    if isinstance(uri, str) and uri.startswith("spotify:user:"):
        return uri.removeprefix("spotify:user:")
    owner_id = data.get("id") if isinstance(data, dict) else None
    return owner_id if isinstance(owner_id, str) else None


def _enrich_owners(
    request: APIRequestContext, discovery: ProfileDiscovery, timeout: int
) -> None:
    for playlist in discovery.playlists:
        try:
            state = embedded_state_from_html(
                _public_embedded_html(request, playlist.playlist_url, timeout)
            )
            owner_id = _owner_from_playlist_state(state, playlist.playlist_id)
        except (ProfileDiscoveryError, SpotifyResponseError):
            owner_id = None
        playlist.playlist_owner_id = owner_id
        if owner_id is None:
            playlist.owned_by_profile_user = None
            playlist.publication_relationship = "ownership_unknown"
        else:
            playlist.owned_by_profile_user = owner_id == discovery.profile.user_id
            playlist.publication_relationship = (
                "owned_and_published"
                if playlist.owned_by_profile_user
                else "published_but_owned_by_another_user"
            )
    update_profile_relationships(discovery)


def _collect_followers_if_requested(
    page: Page,
    reference: ProfileReference,
    result: ProfileDiscovery,
    options: ProfileDiscoveryOptions,
) -> None:
    """Keep follower-route navigation completely outside the default discovery path."""

    if not options.include_followers:
        return
    result.relationships.followers = collect_public_followers(
        page,
        reference.url,
        result.profile.followers.exact_count,
        FollowerCollectionOptions(
            maximum_followers=options.maximum_followers,
            maximum_scroll_iterations=options.follower_max_scroll_iterations,
            maximum_elapsed_seconds=options.follower_max_elapsed_seconds,
            consecutive_no_growth_limit=options.follower_no_growth_limit,
        ),
    )


def discover_profile(
    value: str, options: ProfileDiscoveryOptions | None = None
) -> ProfileDiscovery:
    reference = parse_profile_reference(value)
    options = options or ProfileDiscoveryOptions()
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=not options.headed)
            try:
                context = browser.new_context()
                try:
                    page = context.new_page()
                    document = _public_embedded_html(
                        context.request, reference.url, options.navigation_timeout_ms
                    )
                    result = parse_profile_state(embedded_state_from_html(document), reference)
                    _document_html(page, reference.url, options.navigation_timeout_ms)
                    apply_header_counts(
                        result, _profile_header_texts(page, options.rendered_wait_ms)
                    )
                    declared = result.discovery.declared_playlist_count
                    if declared is not None and len(result.playlists) < declared:
                        _document_html(
                            page, f"{reference.url}/playlists", options.navigation_timeout_ms
                        )
                        result = expand_from_rendered_sections(
                            result,
                            _rendered_sections(page, options.rendered_wait_ms, declared),
                        )
                    if options.enrich_owners:
                        _enrich_owners(context.request, result, options.navigation_timeout_ms)
                    _collect_followers_if_requested(page, reference, result, options)
                    return result
                finally:
                    context.close()
            finally:
                browser.close()
    except ProfileDiscoveryError:
        raise
    except PlaywrightError as exc:
        raise BrowserStartupError(
            "Playwright/Chromium failed during profile discovery. Run "
            "'python -m playwright install chromium' with this Python interpreter and retry."
        ) from exc
