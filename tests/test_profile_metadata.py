from __future__ import annotations

from spotify_public_exporter.profile_discovery import parse_profile_state
from spotify_public_exporter.profile_input import parse_profile_reference
from spotify_public_exporter.profile_metadata import (
    apply_header_counts,
    parse_profile_header_counts,
    profile_image_from_entity,
    update_profile_relationships,
)


PROFILE = parse_profile_reference("https://open.spotify.com/user/example.user")


def state(entity_updates: dict | None = None, total: int = 0) -> dict:
    entity = {
        "__typename": "User",
        "id": "example.user",
        "uri": "spotify:user:example.user",
        "name": "Örnek 👩‍🎤",
        "verified": False,
        "avatar": {
            "sources": [
                {"url": "https://i.scdn.co/low", "width": 64, "height": 64},
                {"url": "https://i.scdn.co/high", "width": 300, "height": 300},
            ]
        },
        "publicPlaylistsV2": {"items": [], "totalCount": total},
    }
    entity.update(entity_updates or {})
    return {
        "entities": {"items": {"spotify:user:example.user": entity}},
        "session": {"product": {"country": "TR"}},
        "seoDescription": "User · SEO text that must not become biography",
    }


def test_identity_schema_11_and_avatar_sources() -> None:
    result = parse_profile_state(state(), PROFILE)
    assert result.schema_version == "1.1"
    assert result.profile.user_id == "example.user"
    assert result.profile.uri == "spotify:user:example.user"
    assert result.profile.url == PROFILE.url
    assert result.profile.display_name == "Örnek 👩‍🎤"
    assert result.profile.entity_type == "User"
    assert result.source.market == "TR"
    assert result.profile.image_url == "https://i.scdn.co/high"
    assert [source.width for source in result.profile.image.sources] == [64, 300]
    assert result.profile.image.sources[1].is_highest_resolution


def test_missing_dimensions_selects_last_embedded_source_without_inventing_dimensions() -> None:
    image = profile_image_from_entity(
        {"avatar": {"sources": [{"url": "https://i.scdn.co/one"}, {"url": "https://i.scdn.co/two"}]}}
    )
    assert image.selected_source_url == "https://i.scdn.co/two"
    assert image.selection_method == "last_embedded_source_when_dimensions_unavailable"
    assert image.sources[0].width is None


def test_missing_image_is_explicit_and_not_download_requested() -> None:
    result = parse_profile_state(state({"avatar": {"sources": []}}), PROFILE)
    assert result.profile.image.selected_source_url is None
    assert result.profile.image.download_requested is False
    assert "did not expose" in (result.profile.image.warning or "")


def test_profile_text_is_null_and_seo_is_not_biography() -> None:
    result = parse_profile_state(state(), PROFILE)
    assert result.profile.description is None
    assert result.profile.biography is None
    assert result.profile.about_text is None
    assert result.profile.status_text is None
    assert result.profile.normalized_plain_text is None


def test_explicit_matching_entity_biography_is_conditionally_supported() -> None:
    result = parse_profile_state(state({"biography": "  Açık biyografi 🎵\nSecond line  "}), PROFILE)
    assert result.profile.biography == "  Açık biyografi 🎵\nSecond line  "
    assert result.profile.description is None


def test_exact_and_formatted_social_counts() -> None:
    counts = parse_profile_header_counts(["12 Public Playlists • 1,234 Followers • 1.2K Following"])
    assert counts["followers"].exact_count == 1234
    assert counts["followers"].formatted_count == "1,234"
    assert counts["following"].exact_count is None
    assert counts["following"].formatted_count == "1.2K"


def test_default_relationships_do_not_claim_unrequested_collection_complete() -> None:
    result = parse_profile_state(state(), PROFILE)
    apply_header_counts(result, ["12 Public Playlists • 32 Followers • 54 Following"])
    assert result.profile.followers.exact_count == 32
    assert result.profile.following.exact_count == 54
    assert result.relationships.followers.status == "available"
    assert result.relationships.followers.collection_requested is False
    assert result.relationships.followers.retrieved_count == 0
    assert result.relationships.followers.is_complete is None
    assert result.relationships.following.status == "unavailable"
    assert result.relationships.following.is_complete is False


def test_missing_social_counts_remain_null() -> None:
    result = parse_profile_state(state(), PROFILE)
    apply_header_counts(result, ["Örnek"])
    assert result.profile.followers.exact_count is None
    assert result.profile.following.exact_count is None


def test_owned_and_external_counts_require_all_owner_ids() -> None:
    first = "1" * 22
    second = "2" * 22
    profile_state = state(
        {
            "publicPlaylistsV2": {
                "totalCount": 2,
                "items": [
                    {"data": {"uri": f"spotify:playlist:{first}", "name": "One"}},
                    {"data": {"uri": f"spotify:playlist:{second}", "name": "Two"}},
                ],
            }
        },
        2,
    )
    result = parse_profile_state(profile_state, PROFILE)
    result.playlists[0].owned_by_profile_user = True
    result.playlists[1].owned_by_profile_user = False
    update_profile_relationships(result)
    assert result.profile.public_playlist_count == 2
    assert result.profile.rendered_public_playlist_count == 2
    assert result.profile.owned_public_playlist_count == 1
    assert result.profile.externally_owned_published_playlist_count == 1
    assert result.discovery.is_complete
    assert result.relationships.public_playlists.is_complete

