from __future__ import annotations

import base64
import json

from spotify_public_exporter.profile_discovery import (
    ProfileDiscoveryOptions,
    _collect_followers_if_requested,
    embedded_state_from_html,
    expand_from_rendered_sections,
    parse_profile_state,
)
from spotify_public_exporter.profile_input import parse_profile_reference


PROFILE = parse_profile_reference("https://open.spotify.com/user/example.user")


def _state(count: int = 2, total: int | None = 2) -> dict:
    public: dict = {
        "items": [
            {
                "_uri": f"spotify:playlist:{str(number) * 22}",
                "data": {
                    "uri": f"spotify:playlist:{str(number) * 22}",
                    "name": f"Liste {number}",
                },
            }
            for number in range(1, count + 1)
        ]
    }
    if total is not None:
        public["totalCount"] = total
    return {
        "entities": {
            "items": {
                "spotify:user:example.user": {
                    "__typename": "User",
                    "id": "example.user",
                    "name": "Örnek",
                    "avatar": {
                        "sources": [
                            {"url": "https://i.scdn.co/small", "width": 64, "height": 64},
                            {"url": "https://i.scdn.co/large", "width": 300, "height": 300},
                        ]
                    },
                    "publicPlaylistsV2": public,
                }
            }
        },
        "recommendations": {
            "items": [{"uri": "spotify:playlist:" + "9" * 22}]
        },
    }


def test_embedded_profile_state_and_localized_structural_section() -> None:
    state = _state()
    encoded = base64.b64encode(json.dumps(state).encode()).decode()
    parsed = embedded_state_from_html(
        f'<html lang="tr"><script id="initialState" type="text/plain">{encoded}</script></html>'
    )
    discovery = parse_profile_state(parsed, PROFILE)
    assert discovery.profile.display_name == "Örnek"
    assert discovery.profile.image_url == "https://i.scdn.co/large"
    assert [item.playlist_id for item in discovery.playlists] == ["1" * 22, "2" * 22]
    assert "9" * 22 not in [item.playlist_id for item in discovery.playlists]
    assert discovery.discovery.status == "complete"


def test_structured_prefix_10_total_12_expands_in_exact_order() -> None:
    discovery = parse_profile_state(_state(10, 12), PROFILE)
    section = [
        (f"https://open.spotify.com/playlist/{str(number) * 22}", f"Name {number}")
        for number in range(1, 13)
    ]
    result = expand_from_rendered_sections(discovery, [section])
    assert [item.playlist_id for item in result.playlists] == [str(n) * 22 for n in range(1, 13)]
    assert len(result.playlists) == 12
    assert result.playlists[10].playlist_id == "11" * 22
    assert result.playlists[11].playlist_id == "12" * 22
    assert result.discovery.status == "complete"


def test_mismatching_show_all_prefix_is_rejected_as_partial() -> None:
    discovery = parse_profile_state(_state(2, 3), PROFILE)
    section = [("spotify:playlist:" + "8" * 22, "Wrong")]
    result = expand_from_rendered_sections(discovery, [section])
    assert len(result.playlists) == 2
    assert result.discovery.status == "partial"
    assert "rejected" in result.discovery.warnings[-1]


def test_duplicate_rendered_cards_preserve_first_occurrence() -> None:
    discovery = parse_profile_state(_state(2, 3), PROFILE)
    section = [
        ("spotify:playlist:" + "1" * 22, "One"),
        ("spotify:playlist:" + "2" * 22, "Two"),
        ("spotify:playlist:" + "2" * 22, "Two duplicate"),
        ("spotify:playlist:" + "3" * 22, "Three"),
    ]
    result = expand_from_rendered_sections(discovery, [section])
    assert [item.playlist_id for item in result.playlists] == ["1" * 22, "2" * 22, "3" * 22]


def test_more_rendered_cards_than_total_are_ignored() -> None:
    discovery = parse_profile_state(_state(2, 3), PROFILE)
    section = [
        ("spotify:playlist:" + character * 22, character)
        for character in ("1", "2", "3", "4")
    ]
    result = expand_from_rendered_sections(discovery, [section])
    assert len(result.playlists) == 3
    assert any("more unique" in warning for warning in result.discovery.warnings)


def test_fewer_rendered_cards_than_total_remains_partial() -> None:
    discovery = parse_profile_state(_state(2, 4), PROFILE)
    section = [
        ("spotify:playlist:" + character * 22, character) for character in ("1", "2", "3")
    ]
    result = expand_from_rendered_sections(discovery, [section])
    assert result.discovery.status == "partial"
    assert result.discovery.discovered_playlist_count == 3


def test_empty_public_profile_section_is_complete_when_total_zero() -> None:
    result = parse_profile_state(_state(0, 0), PROFILE)
    assert result.discovery.is_complete
    assert result.playlists == []


def test_publication_relationship_can_represent_external_owner() -> None:
    result = parse_profile_state(_state(1, 1), PROFILE)
    item = result.playlists[0]
    item.playlist_owner_id = "another-user"
    item.owned_by_profile_user = False
    item.publication_relationship = "published_but_owned_by_another_user"
    assert item.publication_relationship == "published_but_owned_by_another_user"


def test_default_discovery_does_not_navigate_or_collect_follower_route(
    monkeypatch,
) -> None:
    discovery = parse_profile_state(_state(0, 0), PROFILE)

    def forbidden(*args, **kwargs):
        raise AssertionError("follower route must not be touched by default")

    monkeypatch.setattr(
        "spotify_public_exporter.profile_discovery.collect_public_followers", forbidden
    )
    _collect_followers_if_requested(
        object(), PROFILE, discovery, ProfileDiscoveryOptions(include_followers=False)
    )
    assert discovery.relationships.followers.collection_requested is False
