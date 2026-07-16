"""Pure parsing and derived summaries for public Spotify profile metadata."""

from __future__ import annotations

import re
from typing import Any, Iterable

from .profile_models import (
    ProfileDiscovery,
    ProfileImage,
    ProfileImageSource,
    ProfileInfo,
    ProfileRelationships,
    RelationshipCollection,
    SocialCount,
)


_COUNT = re.compile(
    r"(?P<value>[0-9][0-9.,\s]*|[0-9]+(?:\.[0-9]+)?[KMB])\s+"
    r"(?P<label>Public Playlists|Followers|Following)\b",
    re.IGNORECASE,
)
_PLAIN_INTEGER = re.compile(r"^[0-9][0-9.,\s]*$")


def matching_user_entity(state: dict[str, Any], user_id: str) -> dict[str, Any]:
    entities = state.get("entities")
    items = entities.get("items") if isinstance(entities, dict) else None
    entity = items.get(f"spotify:user:{user_id}") if isinstance(items, dict) else None
    return entity if isinstance(entity, dict) else {}


def profile_image_from_entity(entity: dict[str, Any]) -> ProfileImage:
    """Preserve embedded sources and deterministically select the largest known source."""

    raw_sources = (entity.get("avatar") or {}).get("sources") or []
    sources: list[ProfileImageSource] = []
    for raw in raw_sources:
        if not isinstance(raw, dict) or not isinstance(raw.get("url"), str):
            continue
        width = raw.get("width") if isinstance(raw.get("width"), int) and raw["width"] > 0 else None
        height = raw.get("height") if isinstance(raw.get("height"), int) and raw["height"] > 0 else None
        sources.append(
            ProfileImageSource(
                url=raw["url"],
                width=width,
                height=height,
                resolution_category=(f"{width}x{height}" if width and height else None),
            )
        )
    if not sources:
        return ProfileImage(
            warning="Spotify did not expose a public profile image source for this profile."
        )
    known_dimensions = [
        (index, source.width * source.height)
        for index, source in enumerate(sources)
        if source.width is not None and source.height is not None
    ]
    if known_dimensions:
        selected_index = max(known_dimensions, key=lambda item: (item[1], item[0]))[0]
        method = "largest_embedded_pixel_area"
    else:
        selected_index = len(sources) - 1
        method = "last_embedded_source_when_dimensions_unavailable"
    sources[selected_index].is_highest_resolution = True
    return ProfileImage(
        sources=sources,
        selected_source_url=sources[selected_index].url,
        selection_method=method,
    )


def _social_count(value: str) -> SocialCount:
    normalized = value.strip()
    if not _PLAIN_INTEGER.fullmatch(normalized):
        return SocialCount(formatted_count=normalized)
    digits = re.sub(r"[^0-9]", "", normalized)
    return SocialCount(exact_count=int(digits), formatted_count=normalized)


def parse_profile_header_counts(texts: Iterable[str]) -> dict[str, SocialCount]:
    """Parse only explicitly labelled counts from the matching rendered profile header."""

    result: dict[str, SocialCount] = {}
    for text in texts:
        for match in _COUNT.finditer(text):
            label = match.group("label").casefold().replace(" ", "_")
            result.setdefault(label, _social_count(match.group("value")))
    return result


def apply_header_counts(discovery: ProfileDiscovery, texts: Iterable[str]) -> None:
    counts = parse_profile_header_counts(texts)
    followers = counts.get("followers", SocialCount())
    following = counts.get("following", SocialCount())
    displayed_playlists = counts.get("public_playlists", SocialCount())
    discovery.profile.followers = followers
    discovery.profile.following = following
    if displayed_playlists.exact_count is not None:
        discovery.profile.public_playlist_count = displayed_playlists.exact_count

    follower_status = "available" if followers.exact_count is not None else "unavailable"
    follower_warnings: list[str] = []
    if followers.exact_count is None:
        follower_warnings.append("Spotify did not expose an exact public follower count.")
    discovery.relationships.followers = RelationshipCollection(
        status=follower_status,
        collection_requested=False,
        declared_count=followers.exact_count,
        retrieved_count=0,
        is_complete=None,
        warnings=follower_warnings,
    )
    following_warnings = []
    if following.exact_count is not None:
        following_warnings.append(
            "Spotify displayed an exact following count, but denied anonymous access to following identities."
        )
    else:
        following_warnings.append("Spotify did not expose an exact public following count.")
    discovery.relationships.following = RelationshipCollection(
        status="unavailable",
        collection_requested=False,
        declared_count=following.exact_count,
        retrieved_count=0,
        is_complete=False,
        warnings=following_warnings,
    )


def profile_info_from_entity(
    entity: dict[str, Any], user_id: str, url: str, declared_playlists: int | None
) -> ProfileInfo:
    image = profile_image_from_entity(entity)
    entity_uri = entity.get("uri")
    # Profile text is accepted only from fields explicitly tied to this matching user entity.
    explicit_description = entity.get("description")
    explicit_biography = entity.get("biography")
    explicit_about = entity.get("aboutText")
    explicit_status = entity.get("statusText")
    warnings = []
    if not any(
        isinstance(value, str)
        for value in (explicit_description, explicit_biography, explicit_about, explicit_status)
    ):
        warnings.append(
            "Spotify did not expose an explicit user-authored profile description or biography."
        )
    warnings.extend(
        [
            "Spotify did not expose account or profile timestamps.",
            "Spotify did not expose public external or social links for this profile.",
        ]
    )
    display_name = entity.get("name") if isinstance(entity.get("name"), str) else None
    explicit_username = entity.get("username")
    return ProfileInfo(
        user_id=user_id,
        uri=entity_uri if isinstance(entity_uri, str) else f"spotify:user:{user_id}",
        url=url,
        display_name=display_name,
        username=(
            explicit_username
            if isinstance(explicit_username, str) and explicit_username != display_name
            else None
        ),
        image_url=image.selected_source_url,
        entity_type=entity.get("__typename") if isinstance(entity.get("__typename"), str) else None,
        verified=entity.get("verified") if isinstance(entity.get("verified"), bool) else None,
        description=explicit_description if isinstance(explicit_description, str) else None,
        biography=explicit_biography if isinstance(explicit_biography, str) else None,
        about_text=explicit_about if isinstance(explicit_about, str) else None,
        status_text=explicit_status if isinstance(explicit_status, str) else None,
        normalized_plain_text=None,
        public_playlist_count=declared_playlists,
        image=image,
        warnings=warnings,
    )


def initialize_relationships(discovery: ProfileDiscovery) -> ProfileRelationships:
    playlist_items = [item.model_dump(mode="json") for item in discovery.playlists]
    return ProfileRelationships(
        public_playlists=RelationshipCollection(
            status="available" if discovery.discovery.status == "complete" else "partial",
            declared_count=discovery.discovery.declared_playlist_count,
            retrieved_count=len(playlist_items),
            is_complete=discovery.discovery.is_complete,
            items=playlist_items,
            warnings=list(discovery.discovery.warnings),
        ),
        followers=RelationshipCollection(
            status="unavailable",
            collection_requested=False,
            is_complete=None,
            warnings=["Follower identities were not requested."],
        ),
        following=RelationshipCollection(
            status="unavailable",
            collection_requested=False,
            is_complete=False,
            warnings=["Following identities are not anonymously accessible."],
        ),
        followed_artists=RelationshipCollection(
            status="unsupported", is_complete=False,
            warnings=["Spotify did not expose followed artists as a public profile relationship."]
        ),
        recently_played_artists=RelationshipCollection(
            status="unsupported", is_complete=False,
            warnings=["Recently played artists are intentionally excluded from public relationships."]
        ),
        top_artists=RelationshipCollection(
            status="unsupported", is_complete=False,
            warnings=["Spotify did not expose top artists as a structured public relationship."]
        ),
        collaborative_playlists=RelationshipCollection(
            status="unsupported", is_complete=False,
            warnings=["Spotify did not expose a separate collaborative-playlist relationship."]
        ),
        externally_owned_published_playlists=RelationshipCollection(
            status="available", retrieved_count=0, is_complete=None,
            warnings=["Playlist ownership has not yet been resolved."]
        ),
    )


def update_profile_relationships(discovery: ProfileDiscovery) -> None:
    """Synchronize playlist relationship records and ownership-derived counts."""

    discovery.profile.rendered_public_playlist_count = len(discovery.playlists)
    discovery.relationships.public_playlists = RelationshipCollection(
        status="available" if discovery.discovery.is_complete else "partial",
        declared_count=discovery.discovery.declared_playlist_count,
        retrieved_count=len(discovery.playlists),
        is_complete=discovery.discovery.is_complete,
        items=[item.model_dump(mode="json") for item in discovery.playlists],
        warnings=list(discovery.discovery.warnings),
    )
    known = [item for item in discovery.playlists if item.owned_by_profile_user is not None]
    if len(known) != len(discovery.playlists):
        discovery.profile.owned_public_playlist_count = None
        discovery.profile.externally_owned_published_playlist_count = None
        discovery.relationships.externally_owned_published_playlists = RelationshipCollection(
            status="partial",
            retrieved_count=sum(item.owned_by_profile_user is False for item in known),
            is_complete=False,
            items=[
                item.model_dump(mode="json") for item in known if item.owned_by_profile_user is False
            ],
            warnings=["Some displayed playlist owner IDs were unavailable."],
        )
        return
    owned = [item for item in known if item.owned_by_profile_user]
    external = [item for item in known if item.owned_by_profile_user is False]
    discovery.profile.owned_public_playlist_count = len(owned)
    discovery.profile.externally_owned_published_playlist_count = len(external)
    discovery.relationships.externally_owned_published_playlists = RelationshipCollection(
        status="available",
        declared_count=len(external),
        retrieved_count=len(external),
        is_complete=True,
        items=[item.model_dump(mode="json") for item in external],
    )
