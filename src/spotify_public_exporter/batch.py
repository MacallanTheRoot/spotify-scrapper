"""Failure-isolated profile/file/direct batch export orchestration."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable, Literal

from .cover import CoverDownloadOptions, download_playlist_cover
from .errors import SpotifyExporterError
from .exporters import write_csv, write_json, write_sqlite
from .exporters._atomic import write_json_data, write_text_data
from .extractor import ExtractionOptions, extract_playlist
from .filenames import playlist_stem, sanitize_filename
from .input import PlaylistReference
from .input_file import ParsedBatchInput
from .models import PlaylistExport
from .profile_discovery import ProfileDiscoveryOptions, discover_profile
from .profile_image import ProfileImageDownloadOptions, download_profile_image
from .profile_metadata import update_profile_relationships
from .profile_models import (
    BatchManifest,
    BatchPlaylistRecord,
    BatchProfileRecord,
    BatchSummary,
    OutputFiles,
    ProvenanceSource,
    ProfileDiscovery,
)
from .readable import (
    BatchPlaylistDetails,
    render_batch_markdown,
    render_playlist_markdown,
    render_profile_markdown,
    report_local_image_path,
)
from .time_utils import now_utc_iso


BatchFormat = Literal["json", "csv", "sqlite", "all"]


@dataclass(frozen=True, slots=True)
class BatchOptions:
    output: Path = Path("exports")
    format: BatchFormat = "json"
    headed: bool = False
    continue_on_error: bool = True
    download_cover: bool = False
    maximum_cover_bytes: int = 10 * 1024 * 1024
    cover_timeout_seconds: float = 20.0
    download_profile_image: bool = False
    maximum_profile_image_bytes: int = 10 * 1024 * 1024
    profile_image_timeout_seconds: float = 20.0
    include_followers: bool = False
    maximum_followers: int = 500
    readable: bool = False


@dataclass(slots=True)
class BatchResult:
    manifest: BatchManifest
    manifest_path: Path

    @property
    def exit_code(self) -> int:
        if self.manifest.batch.failed_playlist_count or any(
            profile.status == "failed" for profile in self.manifest.profiles
        ):
            return 1
        if self.manifest.batch.partial_playlist_count or any(
            profile.status == "partial" for profile in self.manifest.profiles
        ):
            return 2
        return 0


def _profile_directory(root: Path, user_id: str) -> Path:
    return root / "profiles" / sanitize_filename(user_id, "unknown-profile", 100)


def _playlist_directory(root: Path, name: str | None, playlist_id: str) -> Path:
    base = root / "playlists"
    base.mkdir(parents=True, exist_ok=True)
    stem = playlist_stem(name, playlist_id)
    candidate = base / stem
    existing = {entry.name.casefold(): entry for entry in base.iterdir() if entry.is_dir()}
    collision = existing.get(candidate.name.casefold())
    if collision is None or collision.name == candidate.name:
        return candidate
    number = 2
    while (base / f"{stem}-{number}").name.casefold() in existing:
        number += 1
    return base / f"{stem}-{number}"


def _write_exports(export: PlaylistExport, directory: Path, format_name: BatchFormat) -> OutputFiles:
    directory.mkdir(parents=True, exist_ok=True)
    output = OutputFiles()
    formats = ("json", "csv", "sqlite") if format_name == "all" else (format_name,)
    if "json" in formats:
        output.json_file = str(write_json(export, directory / "playlist.json"))
    if "csv" in formats:
        output.csv_file = str(write_csv(export, directory / "playlist.csv"))
    if "sqlite" in formats:
        output.sqlite_file = str(write_sqlite(export, directory / "playlist.sqlite3"))
    return output


def _finalize_cover(export: PlaylistExport, directory: Path, options: BatchOptions) -> str | None:
    if not options.download_cover:
        return None
    download_playlist_cover(
        export,
        directory,
        CoverDownloadOptions(
            maximum_bytes=options.maximum_cover_bytes,
            timeout_seconds=options.cover_timeout_seconds,
        ),
    )
    cover = export.playlist.cover
    if not cover.downloaded or not cover.local_path:
        return None
    source = Path(cover.local_path)
    target = directory / f"cover{source.suffix.lower()}"
    if source != target:
        source.replace(target)
    cover.local_path = str(target)
    return str(target)


def run_batch(
    inputs: ParsedBatchInput,
    options: BatchOptions,
    *,
    input_type: str,
    extractor: Callable[[str, ExtractionOptions | None], PlaylistExport] = extract_playlist,
    discoverer: Callable[..., object] = discover_profile,
) -> BatchResult:
    root = options.output.resolve()
    root.mkdir(parents=True, exist_ok=True)
    manifest_path = root / "batch-manifest.json"
    manifest = BatchManifest(
        batch=BatchSummary(started_at=now_utc_iso(), input_type=input_type),
        input_warnings=list(inputs.warnings),
    )
    candidates: dict[str, tuple[PlaylistReference, list[ProvenanceSource]]] = {
        key: (reference, list(sources))
        for key, (reference, sources) in inputs.playlists.items()
    }
    duplicates = inputs.duplicate_playlist_entries
    discoveries: dict[str, tuple[ProfileDiscovery, Path]] = {}
    readable_playlists: list[BatchPlaylistDetails] = []
    automatically_discovered_ids: list[str] = []
    try:
        for profile, _profile_sources in inputs.profiles.values():
            try:
                discovery = discoverer(
                    profile.url,
                    ProfileDiscoveryOptions(
                        headed=options.headed,
                        enrich_owners=False,
                        include_followers=options.include_followers,
                        maximum_followers=options.maximum_followers,
                    ),
                )
                profile_dir = _profile_directory(root, profile.user_id)
                if options.download_profile_image:
                    download_profile_image(
                        discovery,
                        root,
                        ProfileImageDownloadOptions(
                            maximum_bytes=options.maximum_profile_image_bytes,
                            timeout_seconds=options.profile_image_timeout_seconds,
                        ),
                    )
                profile_path = write_json_data(
                    discovery.model_dump(mode="json"), profile_dir / "profile.json"
                )
                manifest.profiles.append(
                    BatchProfileRecord(
                        user_id=profile.user_id,
                        url=profile.url,
                        status=discovery.discovery.status,
                        output_file=str(profile_path),
                        profile_output_file=str(profile_path),
                        profile_metadata_status=discovery.profile.metadata_status,
                        playlist_discovery_status=discovery.discovery.status,
                        profile_image_download_requested=discovery.profile.image.download_requested,
                        profile_image_downloaded=discovery.profile.image.downloaded,
                        profile_image_warning=discovery.profile.image.warning,
                        declared_playlist_count=discovery.discovery.declared_playlist_count,
                        discovered_playlist_count=discovery.discovery.discovered_playlist_count,
                        warnings=discovery.discovery.warnings,
                    )
                )
                discoveries[profile.user_id] = (discovery, profile_path)
                for item in discovery.playlists:
                    automatically_discovered_ids.append(item.playlist_id)
                    provenance = ProvenanceSource(
                        source_type="profile_discovery",
                        profile_user_id=profile.user_id,
                        profile_url=profile.url,
                        display_position=item.position,
                    )
                    reference = PlaylistReference(
                        id=item.playlist_id,
                        uri=f"spotify:playlist:{item.playlist_id}",
                        url=item.playlist_url,
                    )
                    if item.playlist_id in candidates:
                        duplicates += 1
                        candidates[item.playlist_id][1].append(provenance)
                    else:
                        candidates[item.playlist_id] = (reference, [provenance])
            except SpotifyExporterError as exc:
                manifest.profiles.append(
                    BatchProfileRecord(
                        user_id=profile.user_id,
                        url=profile.url,
                        status="failed",
                        profile_metadata_status="failed",
                        playlist_discovery_status="failed",
                        profile_image_download_requested=options.download_profile_image,
                        error=str(exc),
                        warnings=["Use a manual playlist URL file as a fallback."],
                    )
                )
                if not options.continue_on_error:
                    break
        manifest.batch.profile_count = len(manifest.profiles)
        manifest.batch.unique_playlist_count = len(candidates)
        manifest.batch.duplicate_playlist_ids_removed = duplicates
        if inputs.profiles and inputs.playlists:
            manifest.comparison = compare_discovery_to_manual(
                automatically_discovered_ids, inputs
            )

        profile_failed_fast = (
            not options.continue_on_error
            and manifest.profiles
            and manifest.profiles[-1].status == "failed"
        )
        if not profile_failed_fast:
            for reference, sources in candidates.values():
                try:
                    export = extractor(reference.url, ExtractionOptions(headed=options.headed))
                    for user_id, (discovery, profile_path) in discoveries.items():
                        for discovered in discovery.playlists:
                            if discovered.playlist_id != reference.id:
                                continue
                            owner_id = export.playlist.owner.id
                            discovered.playlist_owner_id = owner_id
                            if owner_id is None:
                                discovered.owned_by_profile_user = None
                                discovered.publication_relationship = "ownership_unknown"
                            else:
                                discovered.owned_by_profile_user = owner_id == user_id
                                discovered.publication_relationship = (
                                    "owned_and_published"
                                    if discovered.owned_by_profile_user
                                    else "published_but_owned_by_another_user"
                                )
                        update_profile_relationships(discovery)
                        write_json_data(discovery.model_dump(mode="json"), profile_path)
                    directory = _playlist_directory(root, export.playlist.name, reference.id)
                    cover_path = _finalize_cover(export, directory, options)
                    output_files = _write_exports(export, directory, options.format)
                    output_files.cover = cover_path
                    status = "success" if export.completeness.is_complete else "partial"
                    warnings = export.completeness.warnings + export.playlist.warnings
                    if export.playlist.cover.warning:
                        warnings.append(f"Cover: {export.playlist.cover.warning}")
                    playlist_record = BatchPlaylistRecord(
                            playlist_id=reference.id,
                            playlist_name=export.playlist.name,
                            status=status,
                            extraction_complete=export.completeness.is_complete,
                            output_files=output_files,
                            sources=sources,
                            warnings=warnings,
                        )
                    manifest.playlists.append(playlist_record)
                    if options.readable:
                        cover_link = report_local_image_path(
                            export.playlist.cover.local_path, directory
                        )
                        write_text_data(
                            render_playlist_markdown(
                                export,
                                local_cover_path=cover_link,
                            ),
                            directory / "playlist-readable.md",
                        )
                        readable_playlists.append(
                            BatchPlaylistDetails(
                                record=playlist_record,
                                export=export,
                                relative_directory=directory.relative_to(root).as_posix(),
                            )
                        )
                    if status == "success":
                        manifest.batch.successful_playlist_count += 1
                    else:
                        manifest.batch.partial_playlist_count += 1
                    if options.download_cover:
                        if export.playlist.cover.downloaded:
                            manifest.batch.cover_download_success_count += 1
                        else:
                            manifest.batch.cover_download_failure_count += 1
                except (SpotifyExporterError, OSError, ValueError) as exc:
                    manifest.playlists.append(
                        BatchPlaylistRecord(
                            playlist_id=reference.id,
                            status="failed",
                            sources=sources,
                            error=f"{type(exc).__name__}: {exc}",
                        )
                    )
                    manifest.batch.failed_playlist_count += 1
                    if not options.continue_on_error:
                        break
    finally:
        manifest.batch.completed_at = now_utc_iso()
        write_json_data(manifest.model_dump(mode="json", by_alias=True), manifest_path)
        if options.readable:
            for discovery, profile_path in discoveries.values():
                profile_directory = profile_path.parent
                image_link = None
                if discovery.profile.image.downloaded and discovery.profile.image.local_path:
                    image_link = Path(discovery.profile.image.local_path).name
                write_text_data(
                    render_profile_markdown(
                        discovery,
                        local_image_path=image_link,
                    ),
                    profile_directory / "profile-readable.md",
                )
            write_text_data(
                render_batch_markdown(
                    manifest,
                    profiles=(item[0] for item in discoveries.values()),
                    playlists=readable_playlists,
                ),
                root / "batch-readable.md",
            )
    return BatchResult(manifest=manifest, manifest_path=manifest_path)


def compare_discovery_to_manual(
    automatic_ids: Iterable[str], manual: ParsedBatchInput
) -> dict[str, object]:
    automatic = list(dict.fromkeys(automatic_ids))
    automatic_set = set(automatic)
    manual_ids = list(manual.playlists)
    manual_set = set(manual_ids)
    return {
        "ids_present_in_both": [item for item in automatic if item in manual_set],
        "automatic_only_ids": [item for item in automatic if item not in manual_set],
        "manual_only_ids": [item for item in manual_ids if item not in automatic_set],
        "duplicate_entries_in_file": manual.duplicate_playlist_entries,
        "invalid_or_unsupported_lines": manual.invalid_lines,
        "tracking_parameters_removed": manual.tracking_parameters_removed,
        "profile_urls_normalized": manual.profile_urls_normalized,
        "final_unique_playlist_count": len(automatic_set | manual_set),
    }
