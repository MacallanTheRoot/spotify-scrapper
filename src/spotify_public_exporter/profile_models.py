"""Validated profile discovery and batch manifest models."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import Field

from .models import StrictModel


PublicationRelationship = Literal[
    "owned_and_published", "published_but_owned_by_another_user", "ownership_unknown"
]
DiscoveryStatus = Literal["complete", "partial", "failed"]
BatchPlaylistStatus = Literal["success", "partial", "failed", "skipped_duplicate"]
ProfileMetadataStatus = Literal["success", "partial", "failed"]
RelationshipStatus = Literal["available", "partial", "unavailable", "unsupported"]


class ProfileSourceInfo(StrictModel):
    platform: Literal["spotify"] = "spotify"
    retrieved_at: str
    user_login_used: Literal[False] = False
    spotify_oauth_used: Literal[False] = False
    anonymous_session_credentials_used: Literal[True] = True
    extraction_method: str = "embedded_publicPlaylistsV2_with_prefix_validated_rendered_expansion"
    market: str | None = None


class ProfileImageSource(StrictModel):
    url: str
    width: int | None = Field(default=None, ge=1)
    height: int | None = Field(default=None, ge=1)
    content_type: str | None = None
    resolution_category: str | None = None
    is_highest_resolution: bool = False


class ProfileImage(StrictModel):
    sources: list[ProfileImageSource] = Field(default_factory=list)
    selected_source_url: str | None = None
    selection_method: str | None = None
    download_requested: bool = False
    downloaded: bool = False
    local_path: str | None = None
    content_type: str | None = None
    size_bytes: int | None = Field(default=None, ge=0)
    sha256: str | None = None
    warning: str | None = None


class SocialCount(StrictModel):
    exact_count: int | None = Field(default=None, ge=0)
    formatted_count: str | None = None


class RelationshipCollection(StrictModel):
    status: RelationshipStatus
    collection_requested: bool = False
    declared_count: int | None = Field(default=None, ge=0)
    retrieved_count: int = Field(default=0, ge=0)
    is_complete: bool | None = None
    items: list[dict[str, Any]] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class ProfileRelationships(StrictModel):
    public_playlists: RelationshipCollection = Field(
        default_factory=lambda: RelationshipCollection(status="available")
    )
    followers: RelationshipCollection = Field(
        default_factory=lambda: RelationshipCollection(status="unavailable")
    )
    following: RelationshipCollection = Field(
        default_factory=lambda: RelationshipCollection(status="unavailable", is_complete=False)
    )
    followed_artists: RelationshipCollection = Field(
        default_factory=lambda: RelationshipCollection(status="unsupported", is_complete=False)
    )
    recently_played_artists: RelationshipCollection = Field(
        default_factory=lambda: RelationshipCollection(status="unsupported", is_complete=False)
    )
    top_artists: RelationshipCollection = Field(
        default_factory=lambda: RelationshipCollection(status="unsupported", is_complete=False)
    )
    collaborative_playlists: RelationshipCollection = Field(
        default_factory=lambda: RelationshipCollection(status="unsupported", is_complete=False)
    )
    externally_owned_published_playlists: RelationshipCollection = Field(
        default_factory=lambda: RelationshipCollection(status="available")
    )


class ProfileInfo(StrictModel):
    user_id: str
    url: str
    display_name: str | None = None
    image_url: str | None = None
    uri: str | None = None
    username: str | None = None
    entity_type: str | None = None
    verified: bool | None = None
    public_visibility: bool | None = None
    description: str | None = None
    biography: str | None = None
    about_text: str | None = None
    status_text: str | None = None
    normalized_plain_text: str | None = None
    external_links: list[str] = Field(default_factory=list)
    social_links: list[str] = Field(default_factory=list)
    followers: SocialCount = Field(default_factory=SocialCount)
    following: SocialCount = Field(default_factory=SocialCount)
    public_playlist_count: int | None = Field(default=None, ge=0)
    rendered_public_playlist_count: int | None = Field(default=None, ge=0)
    owned_public_playlist_count: int | None = Field(default=None, ge=0)
    externally_owned_published_playlist_count: int | None = Field(default=None, ge=0)
    account_created_at: str | None = None
    profile_created_at: str | None = None
    profile_last_modified_at: str | None = None
    profile_image_modified_at: str | None = None
    image: ProfileImage = Field(default_factory=ProfileImage)
    metadata_status: ProfileMetadataStatus = "success"
    warnings: list[str] = Field(default_factory=list)


class DiscoveredPlaylist(StrictModel):
    position: int = Field(ge=1)
    playlist_id: str
    playlist_name: str | None = None
    playlist_url: str
    discovered_from_profile: Literal[True] = True
    profile_user_id: str
    playlist_owner_id: str | None = None
    owned_by_profile_user: bool | None = None
    publication_relationship: PublicationRelationship = "ownership_unknown"


class DiscoverySummary(StrictModel):
    declared_playlist_count: int | None = Field(default=None, ge=0)
    discovered_playlist_count: int = Field(ge=0)
    is_complete: bool
    status: DiscoveryStatus
    warnings: list[str] = Field(default_factory=list)


class ProfileDiscovery(StrictModel):
    schema_version: Literal["1.1"] = "1.1"
    source: ProfileSourceInfo
    profile: ProfileInfo
    relationships: ProfileRelationships = Field(default_factory=ProfileRelationships)
    discovery: DiscoverySummary
    playlists: list[DiscoveredPlaylist]


class ProvenanceSource(StrictModel):
    source_type: Literal["profile_discovery", "input_file", "direct_cli"]
    profile_user_id: str | None = None
    profile_url: str | None = None
    display_position: int | None = None
    file: str | None = None
    line: int | None = None
    input_label: str | None = None
    argument_position: int | None = None


class OutputFiles(StrictModel):
    json_file: str | None = Field(default=None, serialization_alias="json")
    csv_file: str | None = Field(default=None, serialization_alias="csv")
    sqlite_file: str | None = Field(default=None, serialization_alias="sqlite")
    cover: str | None = None


class BatchPlaylistRecord(StrictModel):
    playlist_id: str
    playlist_name: str | None = None
    status: BatchPlaylistStatus
    extraction_complete: bool | None = None
    output_files: OutputFiles = Field(default_factory=OutputFiles)
    sources: list[ProvenanceSource] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    error: str | None = None


class BatchProfileRecord(StrictModel):
    user_id: str
    url: str
    status: DiscoveryStatus
    output_file: str | None = None
    profile_output_file: str | None = None
    profile_metadata_status: ProfileMetadataStatus = "success"
    playlist_discovery_status: DiscoveryStatus | None = None
    profile_image_download_requested: bool = False
    profile_image_downloaded: bool = False
    profile_image_warning: str | None = None
    declared_playlist_count: int | None = None
    discovered_playlist_count: int = 0
    warnings: list[str] = Field(default_factory=list)
    error: str | None = None


class BatchSummary(StrictModel):
    started_at: str
    completed_at: str | None = None
    input_type: str
    profile_count: int = 0
    unique_playlist_count: int = 0
    successful_playlist_count: int = 0
    failed_playlist_count: int = 0
    partial_playlist_count: int = 0
    cover_download_success_count: int = 0
    cover_download_failure_count: int = 0
    duplicate_playlist_ids_removed: int = 0


class BatchManifest(StrictModel):
    schema_version: Literal["1.1"] = "1.1"
    batch: BatchSummary
    profiles: list[BatchProfileRecord] = Field(default_factory=list)
    playlists: list[BatchPlaylistRecord] = Field(default_factory=list)
    input_warnings: list[str] = Field(default_factory=list)
    comparison: dict[str, Any] | None = None
