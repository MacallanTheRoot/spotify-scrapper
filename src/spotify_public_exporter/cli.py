"""Command-line interface."""

from __future__ import annotations

import json
import inspect as inspect_module
import traceback
from enum import Enum
from importlib.metadata import PackageNotFoundError, version as distribution_version
from pathlib import Path
from typing import Annotated, Any, Callable, TypeVar

import typer

from .cover import CoverDownloadOptions, download_playlist_cover
from .batch import BatchOptions, run_batch
from .errors import (
    BrowserStartupError,
    InputFileError,
    InvalidPlaylistInputError,
    InvalidProfileInputError,
    RequestCaptureError,
    SpotifyExporterError,
    SpotifyResponseError,
)
from .exporters._atomic import write_json_data, write_text_data
from .exporters import write_csv, write_json, write_sqlite
from .extractor import ExtractionOptions, extract_playlist
from .filenames import playlist_stem, sanitize_filename, unique_path
from .logging_utils import configure_logging
from .input_file import parse_direct_references, parse_input_file
from .profile_discovery import ProfileDiscoveryOptions, discover_profile as discover_public_profile
from .profile_image import ProfileImageDownloadOptions, download_profile_image
from .readable import (
    render_playlist_markdown,
    render_profile_markdown,
    report_local_image_path,
)


app = typer.Typer(
    name="spotify-public-exporter",
    help="Inspect and export publicly accessible Spotify playlist and profile metadata.",
    epilog=(
        "Examples:\n"
        "  spe i https://open.spotify.com/playlist/PLAYLIST_ID\n"
        "  spe ep https://open.spotify.com/user/USER_ID\n"
        "  spe ef playlists.txt\n\n"
        "No Spotify login or OAuth is required. Only public metadata is processed.\n"
        "Profile-image download is opt-in; `spe dp PROFILE -P` uses ./exports when -o is omitted."
    ),
    no_args_is_help=True,
    context_settings={"help_option_names": ["-h", "--help"]},
)


CommandFunction = TypeVar("CommandFunction", bound=Callable[..., Any])


def _package_version() -> str:
    try:
        return distribution_version("spotify-public-exporter")
    except PackageNotFoundError:
        return "unknown"


def _version_callback(value: bool) -> None:
    if value:
        typer.echo(_package_version())
        raise typer.Exit()


@app.callback()
def main(
    version: Annotated[
        bool | None,
        typer.Option(
            "--version",
            callback=_version_callback,
            is_eager=True,
            help="Show the installed package version and exit.",
        ),
    ] = None,
) -> None:
    """Inspect and export public Spotify metadata without login or OAuth."""


def command_with_alias(name: str, alias: str, summary: str) -> Callable[[CommandFunction], CommandFunction]:
    """Register one implementation under a long command name and a visible alias."""

    def decorator(function: CommandFunction) -> CommandFunction:
        details = inspect_module.cleandoc(function.__doc__ or summary)
        app.command(name=name, help=details, short_help=f"{summary} (alias: {alias})")(function)
        app.command(
            name=alias,
            help=f"Alias for `{name}`.\n\n{details}",
            short_help=f"Alias for {name}: {summary}",
        )(function)
        return function

    return decorator


def _error_action(exc: BaseException) -> str:
    if isinstance(exc, BrowserStartupError):
        return "Install the managed browser with: python -m playwright install chromium"
    if isinstance(exc, (InvalidPlaylistInputError, InvalidProfileInputError)):
        return "Check that the reference is a supported public Spotify playlist or profile URL."
    if isinstance(exc, InputFileError):
        return "Check the file path and UTF-8 contents, then try again."
    if isinstance(exc, RequestCaptureError):
        return "Spotify may be showing a login wall or CAPTCHA; retry later without bypassing it."
    if isinstance(exc, SpotifyResponseError):
        return "Check the network connection and retry; Spotify may be unavailable or rate-limiting requests."
    if isinstance(exc, OSError):
        return "Check the output path, directory permissions, and available disk space."
    return "Retry with --verbose for additional diagnostics."


def _fail(exc: BaseException, verbose: bool) -> None:
    typer.echo(f"Error: {exc}", err=True)
    typer.echo(_error_action(exc), err=True)
    if verbose:
        traceback.print_exc()
    raise typer.Exit(1)


class OutputFormat(str, Enum):
    json = "json"
    csv = "csv"
    sqlite = "sqlite"


class BatchOutputFormat(str, Enum):
    json = "json"
    csv = "csv"
    sqlite = "sqlite"
    all = "all"


def _extract(value: str, headed: bool, verbose: bool):
    logger = configure_logging(verbose)
    logger.info("starting anonymous public-playlist extraction")
    result = extract_playlist(value, ExtractionOptions(headed=headed))
    logger.info("playlist extraction completed")
    return result


def _summary(result: object) -> dict[str, object]:
    export = result
    return {
        "playlist_name": export.playlist.name,
        "playlist_id": export.playlist.id,
        "declared_item_count": export.playlist.declared_item_count,
        "retrieved_item_count": export.playlist.retrieved_item_count,
        "music_track_count": export.playlist.music_track_count,
        "episode_count": export.playlist.episode_count,
        "local_track_count": export.playlist.local_track_count,
        "unavailable_item_count": export.playlist.unavailable_item_count,
        "total_duration": export.playlist.duration.total_duration_formatted,
        "total_duration_is_complete": export.playlist.duration.is_complete,
        "items_with_duration": export.playlist.duration.items_with_duration,
        "items_missing_duration": export.playlist.duration.items_missing_duration,
        "exact_playlist_creation_date": export.playlist.creation_date,
        "estimated_creation_date": export.playlist.estimated_creation_date,
        "creation_date_method": export.playlist.creation_date_method,
        "cover_source_url": export.playlist.cover.source_url,
        "is_complete": export.completeness.is_complete,
        "revision_consistent": export.completeness.revision_consistent,
        "warnings": export.completeness.warnings + export.playlist.warnings,
    }


@command_with_alias("inspect", "i", "Inspect one public playlist without writing files.")
def inspect(
    playlist: Annotated[str, typer.Argument(help="Public Spotify playlist URL or spotify:playlist URI")],
    headed: Annotated[bool, typer.Option("--headed", "-H", help="Show Chromium for debugging")] = False,
    verbose: Annotated[bool, typer.Option("--verbose", "-v")] = False,
    readable: Annotated[
        bool,
        typer.Option(
            "--readable",
            "-r",
            help="Print a concise human-readable report instead of raw JSON.",
        ),
    ] = False,
) -> None:
    """Inspect availability and completeness without writing files.

    Input: a public Spotify playlist URL or spotify:playlist URI.
    Output: a JSON summary, or Markdown with --readable; no files are created.

    Example: spe i https://open.spotify.com/playlist/PLAYLIST_ID

    Exit 0 means complete, 2 means a partial snapshot, and 1 means failure.
    """

    try:
        result = _extract(playlist, headed, verbose)
        if readable:
            typer.echo(render_playlist_markdown(result), nl=False)
        else:
            typer.echo(json.dumps(_summary(result), ensure_ascii=False, indent=2))
        if not result.completeness.is_complete:
            raise typer.Exit(2)
    except (SpotifyExporterError, OSError) as exc:
        _fail(exc, verbose)


@command_with_alias("export", "e", "Export one public playlist to JSON, CSV, or SQLite.")
def export(
    playlist: Annotated[str, typer.Argument(help="Public Spotify playlist URL or spotify:playlist URI")],
    format: Annotated[OutputFormat, typer.Option("--format", "-f")] = OutputFormat.json,
    output: Annotated[Path, typer.Option("--output", "-o", help="Output directory")] = Path("exports"),
    headed: Annotated[bool, typer.Option("--headed", "-H", help="Show Chromium for debugging")] = False,
    verbose: Annotated[bool, typer.Option("--verbose", "-v")] = False,
    download_cover: Annotated[
        bool, typer.Option("--download-cover", "-c", help="Download only the public playlist cover")
    ] = False,
    max_cover_bytes: Annotated[
        int, typer.Option("--max-cover-bytes", min=1, help="Maximum accepted cover size")
    ] = 10 * 1024 * 1024,
    cover_timeout: Annotated[
        float, typer.Option("--cover-timeout", min=0.1, help="Cover request timeout in seconds")
    ] = 20.0,
    readable: Annotated[
        bool,
        typer.Option(
            "--readable",
            "-r",
            help="Generate human-readable Markdown reports alongside normal exports.",
        ),
    ] = False,
) -> None:
    """Extract and export every publicly accessible playlist occurrence.

    Input: a public Spotify playlist URL or spotify:playlist URI.
    Output: one JSON file by default, or CSV/SQLite selected with --format.
    --readable adds playlist-readable.md without changing that machine format.

    Example: spe e PLAYLIST_URL -f json -o ./exports -c

    Exit 0 means complete, 2 means a partial snapshot was saved, and 1 means failure.
    """

    try:
        result = _extract(playlist, headed, verbose)
        directory = output.resolve()
        if download_cover:
            download_playlist_cover(
                result,
                directory,
                CoverDownloadOptions(
                    maximum_bytes=max_cover_bytes,
                    timeout_seconds=cover_timeout,
                ),
            )
        stem = playlist_stem(result.playlist.name, result.playlist.id)
        if format is OutputFormat.json:
            path = write_json(result, unique_path(directory, stem, ".json"))
        elif format is OutputFormat.csv:
            path = write_csv(result, unique_path(directory, stem, ".csv"))
        else:
            path = write_sqlite(result, unique_path(directory, stem, ".sqlite3"))
        if readable:
            write_text_data(
                render_playlist_markdown(
                    result,
                    local_cover_path=report_local_image_path(
                        result.playlist.cover.local_path, directory
                    ),
                ),
                directory / "playlist-readable.md",
            )
        response = _summary(result)
        response["output_file"] = str(path)
        response["cover"] = result.playlist.cover.model_dump()
        typer.echo(json.dumps(response, ensure_ascii=False, indent=2))
        if not result.completeness.is_complete:
            raise typer.Exit(2)
    except (SpotifyExporterError, OSError) as exc:
        _fail(exc, verbose)


def _batch_options(
    output: Path,
    format: BatchOutputFormat,
    headed: bool,
    continue_on_error: bool,
    download_cover: bool,
    max_cover_bytes: int,
    cover_timeout: float,
    download_profile_image_requested: bool,
    max_profile_image_bytes: int,
    profile_image_timeout: float,
    include_followers: bool,
    max_followers: int,
    readable: bool = False,
) -> BatchOptions:
    return BatchOptions(
        output=output,
        format=format.value,
        headed=headed,
        continue_on_error=continue_on_error,
        download_cover=download_cover,
        maximum_cover_bytes=max_cover_bytes,
        cover_timeout_seconds=cover_timeout,
        download_profile_image=download_profile_image_requested,
        maximum_profile_image_bytes=max_profile_image_bytes,
        profile_image_timeout_seconds=profile_image_timeout,
        include_followers=include_followers,
        maximum_followers=max_followers,
        readable=readable,
    )


def _batch_summary(result: object) -> dict[str, object]:
    manifest = result.manifest
    return {
        "profiles_processed": manifest.batch.profile_count,
        "profiles_successfully_discovered": sum(
            profile.status != "failed" for profile in manifest.profiles
        ),
        "unique_playlists": manifest.batch.unique_playlist_count,
        "duplicate_playlist_ids_removed": manifest.batch.duplicate_playlist_ids_removed,
        "successful_playlist_exports": manifest.batch.successful_playlist_count,
        "partial_playlist_exports": manifest.batch.partial_playlist_count,
        "failed_playlist_exports": manifest.batch.failed_playlist_count,
        "cover_download_successes": manifest.batch.cover_download_success_count,
        "cover_download_failures": manifest.batch.cover_download_failure_count,
        "manifest_path": str(result.manifest_path),
    }


def _finish_batch(result: object) -> None:
    typer.echo(json.dumps(_batch_summary(result), ensure_ascii=False, indent=2))
    if result.exit_code == 1:
        typer.echo(
            f"Error: One or more batch operations failed. Review the manifest: {result.manifest_path}",
            err=True,
        )
        raise typer.Exit(1)
    if result.exit_code == 2:
        typer.echo(
            f"Warning: The batch contains partial results. Review the manifest: {result.manifest_path}",
            err=True,
        )
        raise typer.Exit(result.exit_code)


def _profile_summary(result: object) -> dict[str, object]:
    profile = result.profile
    followers = result.relationships.followers
    following = result.relationships.following
    return {
        "profile": profile.display_name,
        "user_id": profile.user_id,
        "followers": profile.followers.exact_count
        if profile.followers.exact_count is not None
        else "unavailable",
        "following": profile.following.exact_count
        if profile.following.exact_count is not None
        else "unavailable",
        "followers_retrieved": followers.retrieved_count,
        "followers_collection_requested": followers.collection_requested,
        "followers_complete": followers.is_complete,
        "public_playlists": profile.public_playlist_count,
        "profile_description": profile.description or "unavailable",
        "profile_image": "available" if profile.image.selected_source_url else "unavailable",
        "profile_image_downloaded": profile.image.downloaded,
        "following_relationship_status": following.status,
        "discovery_status": result.discovery.status,
    }


@command_with_alias("discover-profile", "dp", "Discover playlists published on a public profile.")
def discover_profile_command(
    profile: Annotated[str, typer.Argument(help="Public HTTPS Spotify user profile URL")],
    output: Annotated[Path | None, typer.Option("--output", "-o")] = None,
    headed: Annotated[bool, typer.Option("--headed", "-H")] = False,
    verbose: Annotated[bool, typer.Option("--verbose", "-v")] = False,
    download_profile_image_requested: Annotated[
        bool,
        typer.Option(
            "--download-profile-image",
            "-P",
            help="Download only the selected public profile image (uses ./exports without -o)",
        ),
    ] = False,
    max_profile_image_bytes: Annotated[
        int, typer.Option("--max-profile-image-bytes", min=1)
    ] = 10 * 1024 * 1024,
    profile_image_timeout: Annotated[
        float, typer.Option("--profile-image-timeout", min=0.1)
    ] = 20.0,
    include_followers: Annotated[
        bool, typer.Option("--include-followers", help="Enumerate public follower identities")
    ] = False,
    max_followers: Annotated[
        int, typer.Option("--max-followers", min=1, help="Maximum follower identities to collect")
    ] = 500,
    summary: Annotated[bool, typer.Option("--summary", "-s")] = False,
    readable: Annotated[
        bool,
        typer.Option(
            "--readable",
            "-r",
            help="Print a concise human-readable report instead of raw JSON.",
        ),
    ] = False,
) -> None:
    """Discover ordered playlists from a public Spotify profile.

    Input: a public HTTPS Spotify user-profile URL.
    Output: JSON, or Markdown with --readable, on standard output. With --output,
    profile.json is written atomically and --readable also adds profile-readable.md.
    -P downloads only the selected profile image; without -o it uses ./exports.
    Follower identities are collected only with --include-followers and remain bounded.

    Example: spe dp https://open.spotify.com/user/USER_ID -P -o ./exports

    Exit 0 means complete discovery, 2 means partial discovery, and 1 means failure.
    """

    configure_logging(verbose)
    try:
        result = discover_public_profile(
            profile,
            ProfileDiscoveryOptions(
                headed=headed,
                enrich_owners=True,
                include_followers=include_followers,
                maximum_followers=max_followers,
            ),
        )
        if download_profile_image_requested:
            image_root = (output or Path("exports")).resolve()
            download_profile_image(
                result,
                image_root,
                ProfileImageDownloadOptions(
                    maximum_bytes=max_profile_image_bytes,
                    timeout_seconds=profile_image_timeout,
                ),
            )
        document = result.model_dump(mode="json")
        if output is not None:
            target = (
                output.resolve()
                / "profiles"
                / sanitize_filename(result.profile.user_id, "unknown-profile", 100)
                / "profile.json"
            )
            write_json_data(document, target)
            if readable:
                image_link = None
                if result.profile.image.downloaded and result.profile.image.local_path:
                    image_link = Path(result.profile.image.local_path).name
                write_text_data(
                    render_profile_markdown(result, local_image_path=image_link),
                    target.parent / "profile-readable.md",
                )
        if readable:
            image_link = None
            if result.profile.image.downloaded and result.profile.image.local_path:
                image_link = Path(result.profile.image.local_path).name
            typer.echo(
                render_profile_markdown(result, local_image_path=image_link),
                nl=False,
            )
        else:
            typer.echo(
                json.dumps(_profile_summary(result) if summary else document, ensure_ascii=False, indent=2)
            )
        if not result.discovery.is_complete:
            raise typer.Exit(2)
        if include_followers and result.relationships.followers.is_complete is not True:
            raise typer.Exit(2)
    except (SpotifyExporterError, OSError) as exc:
        _fail(exc, verbose)


def _run_batch_cli(
    parsed: object,
    *,
    input_type: str,
    output: Path,
    format: BatchOutputFormat,
    headed: bool,
    continue_on_error: bool,
    download_cover: bool,
    max_cover_bytes: int,
    cover_timeout: float,
    download_profile_image_requested: bool,
    max_profile_image_bytes: int,
    profile_image_timeout: float,
    include_followers: bool,
    max_followers: int,
    verbose: bool,
    readable: bool = False,
) -> None:
    try:
        result = run_batch(
            parsed,
            _batch_options(
                output,
                format,
                headed,
                continue_on_error,
                download_cover,
                max_cover_bytes,
                cover_timeout,
                download_profile_image_requested,
                max_profile_image_bytes,
                profile_image_timeout,
                include_followers,
                max_followers,
                readable,
            ),
            input_type=input_type,
        )
        _finish_batch(result)
    except (SpotifyExporterError, OSError) as exc:
        _fail(exc, verbose)


def _batch_common(
    parsed: object,
    input_type: str,
    output: Path,
    format: BatchOutputFormat,
    headed: bool,
    continue_on_error: bool,
    download_cover: bool,
    max_cover_bytes: int,
    cover_timeout: float,
    verbose: bool,
    download_profile_image_requested: bool,
    max_profile_image_bytes: int,
    profile_image_timeout: float,
    include_followers: bool,
    max_followers: int,
    readable: bool = False,
) -> None:
    configure_logging(verbose)
    _run_batch_cli(
        parsed,
        input_type=input_type,
        output=output,
        format=format,
        headed=headed,
        continue_on_error=continue_on_error,
        download_cover=download_cover,
        max_cover_bytes=max_cover_bytes,
        cover_timeout=cover_timeout,
        download_profile_image_requested=download_profile_image_requested,
        max_profile_image_bytes=max_profile_image_bytes,
        profile_image_timeout=profile_image_timeout,
        include_followers=include_followers,
        max_followers=max_followers,
        verbose=verbose,
        readable=readable,
    )


@command_with_alias("export-profile", "ep", "Discover and export every public profile playlist.")
def export_profile_command(
    profile: Annotated[str, typer.Argument(help="Public HTTPS Spotify user profile URL")],
    format: Annotated[BatchOutputFormat, typer.Option("--format", "-f")] = BatchOutputFormat.json,
    output: Annotated[Path, typer.Option("--output", "-o")] = Path("exports"),
    headed: Annotated[bool, typer.Option("--headed", "-H")] = False,
    continue_on_error: Annotated[
        bool, typer.Option("--continue-on-error/--fail-fast", "-k/-x")
    ] = True,
    download_cover: Annotated[bool, typer.Option("--download-cover", "-c")] = False,
    max_cover_bytes: Annotated[int, typer.Option("--max-cover-bytes", min=1)] = 10 * 1024 * 1024,
    cover_timeout: Annotated[float, typer.Option("--cover-timeout", min=0.1)] = 20.0,
    download_profile_image_requested: Annotated[
        bool, typer.Option("--download-profile-image", "-P")
    ] = False,
    max_profile_image_bytes: Annotated[
        int, typer.Option("--max-profile-image-bytes", min=1)
    ] = 10 * 1024 * 1024,
    profile_image_timeout: Annotated[
        float, typer.Option("--profile-image-timeout", min=0.1)
    ] = 20.0,
    include_followers: Annotated[bool, typer.Option("--include-followers")] = False,
    max_followers: Annotated[int, typer.Option("--max-followers", min=1)] = 500,
    verbose: Annotated[bool, typer.Option("--verbose", "-v")] = False,
    readable: Annotated[
        bool, typer.Option("--readable", "-r", help="Generate human-readable Markdown reports alongside normal exports.")
    ] = False,
) -> None:
    """Discover and export every unique public playlist displayed by a profile.

    Input: a public HTTPS Spotify user-profile URL.
    Output: per-playlist exports, profile.json, and an atomic batch-manifest.json.
    --readable adds profile, playlist, and root batch Markdown reports.
    -P downloads the profile image; -c independently downloads playlist covers.

    Example: spe ep PROFILE_URL -f csv -o ./exports -c

    Continues after item failures by default. Exit 0 means success, 2 means partial,
    and 1 means one or more profile or playlist failures.
    """

    try:
        parsed = parse_direct_references([profile])
        if not parsed.profiles:
            details = parsed.warnings[0] if parsed.warnings else "Invalid Spotify profile URL"
            raise InvalidProfileInputError(details)
        _batch_common(
            parsed, "profile", output, format, headed,
            continue_on_error, download_cover, max_cover_bytes, cover_timeout, verbose,
            download_profile_image_requested, max_profile_image_bytes,
            profile_image_timeout, include_followers, max_followers, readable
        )
    except (SpotifyExporterError, OSError) as exc:
        _fail(exc, verbose)


@command_with_alias("export-file", "ef", "Export references from a UTF-8 text file.")
def export_file_command(
    input_file: Annotated[Path, typer.Argument(help="UTF-8 mixed Spotify reference file")],
    format: Annotated[BatchOutputFormat, typer.Option("--format", "-f")] = BatchOutputFormat.json,
    output: Annotated[Path, typer.Option("--output", "-o")] = Path("exports"),
    headed: Annotated[bool, typer.Option("--headed", "-H")] = False,
    continue_on_error: Annotated[
        bool, typer.Option("--continue-on-error/--fail-fast", "-k/-x")
    ] = True,
    download_cover: Annotated[bool, typer.Option("--download-cover", "-c")] = False,
    max_cover_bytes: Annotated[int, typer.Option("--max-cover-bytes", min=1)] = 10 * 1024 * 1024,
    cover_timeout: Annotated[float, typer.Option("--cover-timeout", min=0.1)] = 20.0,
    download_profile_image_requested: Annotated[
        bool, typer.Option("--download-profile-image", "-P")
    ] = False,
    max_profile_image_bytes: Annotated[
        int, typer.Option("--max-profile-image-bytes", min=1)
    ] = 10 * 1024 * 1024,
    profile_image_timeout: Annotated[
        float, typer.Option("--profile-image-timeout", min=0.1)
    ] = 20.0,
    include_followers: Annotated[bool, typer.Option("--include-followers")] = False,
    max_followers: Annotated[int, typer.Option("--max-followers", min=1)] = 500,
    verbose: Annotated[bool, typer.Option("--verbose", "-v")] = False,
    readable: Annotated[
        bool, typer.Option("--readable", "-r", help="Generate human-readable Markdown reports alongside normal exports.")
    ] = False,
) -> None:
    """Discover profiles and export playlists from a UTF-8 mixed input file.

    Input: a UTF-8 file containing playlist/profile references, labels, and comments.
    Output: per-playlist exports, profile records, and an atomic batch manifest.
    --readable adds profile, playlist, and root batch Markdown reports.

    Example: spe ef playlists.txt -o ./exports -c

    Continues after item failures by default. Exit 0 means success, 2 means partial,
    and 1 means invalid input or one or more processing failures.
    """

    try:
        if not input_file.exists():
            raise InputFileError(f"Input file not found: {input_file}")
        parsed = parse_input_file(input_file)
        if not parsed.playlists and not parsed.profiles:
            raise InputFileError("Input file contains no valid Spotify playlist or profile references")
        _batch_common(
            parsed, "file", output, format, headed,
            continue_on_error, download_cover, max_cover_bytes, cover_timeout, verbose,
            download_profile_image_requested, max_profile_image_bytes,
            profile_image_timeout, include_followers, max_followers, readable
        )
    except (SpotifyExporterError, OSError) as exc:
        _fail(exc, verbose)


@command_with_alias("export-batch", "eb", "Export directly supplied profile and playlist references.")
def export_batch_command(
    references: Annotated[list[str], typer.Argument(help="Profile and/or playlist references")],
    format: Annotated[BatchOutputFormat, typer.Option("--format", "-f")] = BatchOutputFormat.json,
    output: Annotated[Path, typer.Option("--output", "-o")] = Path("exports"),
    headed: Annotated[bool, typer.Option("--headed", "-H")] = False,
    continue_on_error: Annotated[
        bool, typer.Option("--continue-on-error/--fail-fast", "-k/-x")
    ] = True,
    download_cover: Annotated[bool, typer.Option("--download-cover", "-c")] = False,
    max_cover_bytes: Annotated[int, typer.Option("--max-cover-bytes", min=1)] = 10 * 1024 * 1024,
    cover_timeout: Annotated[float, typer.Option("--cover-timeout", min=0.1)] = 20.0,
    download_profile_image_requested: Annotated[
        bool, typer.Option("--download-profile-image", "-P")
    ] = False,
    max_profile_image_bytes: Annotated[
        int, typer.Option("--max-profile-image-bytes", min=1)
    ] = 10 * 1024 * 1024,
    profile_image_timeout: Annotated[
        float, typer.Option("--profile-image-timeout", min=0.1)
    ] = 20.0,
    include_followers: Annotated[bool, typer.Option("--include-followers")] = False,
    max_followers: Annotated[int, typer.Option("--max-followers", min=1)] = 500,
    verbose: Annotated[bool, typer.Option("--verbose", "-v")] = False,
    readable: Annotated[
        bool, typer.Option("--readable", "-r", help="Generate human-readable Markdown reports alongside normal exports.")
    ] = False,
) -> None:
    """Export unique playlists from directly supplied profile and playlist references.

    Input: one or more public profile URLs, playlist URLs, or playlist URIs.
    Output: per-playlist exports, optional profile records, and an atomic manifest.
    --readable adds profile, playlist, and root batch Markdown reports.

    Example: spe eb PROFILE_URL spotify:playlist:PLAYLIST_ID -o ./exports

    Continues after item failures by default. Exit 0 means success, 2 means partial,
    and 1 means invalid input or one or more processing failures.
    """

    try:
        parsed = parse_direct_references(references)
        if not parsed.playlists and not parsed.profiles:
            details = parsed.warnings[0] if parsed.warnings else "No references were supplied"
            raise InputFileError(f"Empty batch input: {details}")
        _batch_common(
            parsed, "direct", output, format, headed,
            continue_on_error, download_cover, max_cover_bytes, cover_timeout, verbose,
            download_profile_image_requested, max_profile_image_bytes,
            profile_image_timeout, include_followers, max_followers, readable
        )
    except (SpotifyExporterError, OSError) as exc:
        _fail(exc, verbose)


if __name__ == "__main__":
    app()
