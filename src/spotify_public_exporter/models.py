"""Validated export schema models."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SourceInfo(StrictModel):
    platform: Literal["spotify"] = "spotify"
    playlist_url: str
    retrieved_at: str
    user_login_used: Literal[False] = False
    spotify_oauth_used: Literal[False] = False
    anonymous_session_credentials_used: Literal[True] = True
    extraction_method: Literal["anonymous_browser_runtime_request_capture"] = (
        "anonymous_browser_runtime_request_capture"
    )
    market: str | None = None


class PublicUser(StrictModel):
    id: str | None = None
    name: str | None = None
    url: str | None = None


class CoverMetadata(StrictModel):
    source_url: str | None = None
    download_requested: bool = False
    downloaded: bool = False
    local_path: str | None = None
    content_type: str | None = None
    size_bytes: int | None = None
    sha256: str | None = None
    warning: str | None = None


class DurationSummary(StrictModel):
    total_duration_ms: int
    total_duration_seconds: int
    total_duration_formatted: str
    items_with_duration: int
    items_missing_duration: int
    is_complete: bool


class CollectionInfo(StrictModel):
    type: Literal["album", "show"] | None = None
    id: str | None = None
    name: str | None = None
    uri: str | None = None
    url: str | None = None


AvailabilityStatus = Literal["playable", "restricted", "metadata_not_found", "unknown"]
ItemType = Literal["track", "episode", "local_track", "unavailable", "unknown"]


class PlaylistItem(StrictModel):
    position: int = Field(ge=1)
    occurrence_uid: str | None = None
    id: str | None = None
    uri: str | None = None
    url: str | None = None
    item_type: ItemType
    name: str | None = None
    creators: list[str] = Field(default_factory=list)
    collection: CollectionInfo = Field(default_factory=CollectionInfo)
    release_date: str | None = None
    release_date_precision: str | None = None
    duration_ms: int | None = Field(default=None, ge=0)
    duration_formatted: str | None = None
    explicit: bool | None = None
    isrc: None = None
    added_at: str | None = None
    added_at_utc: str | None = None
    added_by: PublicUser = Field(default_factory=PublicUser)
    is_local: bool
    availability_status: AvailabilityStatus
    availability_reason: str | None = None
    warnings: list[str] = Field(default_factory=list)


class PlaylistMetadata(StrictModel):
    id: str
    url: str
    name: str | None = None
    description: str | None = None
    visibility_label: Literal["public"] = "public"
    owner: PublicUser = Field(default_factory=PublicUser)
    cover: CoverMetadata = Field(default_factory=CoverMetadata)
    save_count: int | None = Field(default=None, ge=0)
    declared_item_count: int | None = Field(default=None, ge=0)
    retrieved_item_count: int = Field(ge=0)
    music_track_count: int = Field(ge=0)
    episode_count: int = Field(ge=0)
    local_track_count: int = Field(ge=0)
    unavailable_item_count: int = Field(ge=0)
    other_item_count: int = Field(ge=0)
    revision_id: str | None = None
    duration: DurationSummary
    creation_date: None = None
    estimated_creation_date: str | None = None
    creation_date_method: Literal["earliest_available_item_added_at"] | None = None
    last_modified_at: None = None
    warnings: list[str] = Field(default_factory=list)


class Completeness(StrictModel):
    expected_count: int | None = Field(default=None, ge=0)
    retrieved_count: int = Field(ge=0)
    parsed_count: int = Field(ge=0)
    failed_count: int = Field(ge=0)
    missing_count: int = Field(ge=0)
    repeated_page_detected: bool
    missing_offsets: list[int] = Field(default_factory=list)
    revision_consistent: bool | None = None
    is_complete: bool
    warnings: list[str] = Field(default_factory=list)


class PlaylistExport(StrictModel):
    schema_version: Literal["1.0"] = "1.0"
    source: SourceInfo
    playlist: PlaylistMetadata
    items: list[PlaylistItem]
    completeness: Completeness

