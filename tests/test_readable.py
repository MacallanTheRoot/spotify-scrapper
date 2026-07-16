from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

import spotify_public_exporter.cli as cli
from spotify_public_exporter.batch import BatchOptions, run_batch
from spotify_public_exporter.exporters._atomic import write_text_data
from spotify_public_exporter.models import (
    CollectionInfo,
    Completeness,
    DurationSummary,
    PlaylistExport,
    PlaylistItem,
    PlaylistMetadata,
    PublicUser,
    SourceInfo,
)
from spotify_public_exporter.profile_models import (
    DiscoveredPlaylist,
    DiscoverySummary,
    ProfileDiscovery,
    ProfileInfo,
    ProfileRelationships,
    ProfileSourceInfo,
    RelationshipCollection,
    SocialCount,
)
from spotify_public_exporter.input_file import parse_direct_references
from spotify_public_exporter.readable import (
    render_batch_markdown,
    render_playlist_markdown,
    render_profile_markdown,
)


PLAYLIST_ID = "4ANVDtJVtVMVc2Nk79VU1M"
runner = CliRunner()


def playlist_export(*, complete: bool = True) -> PlaylistExport:
    items = [
        PlaylistItem(
            position=1,
            occurrence_uid="one",
            id="track-one",
            url="https://open.spotify.com/track/track-one",
            item_type="track",
            name="Pipe | [Track] <tag> `code` *star* _under_ #hash 🎵",
            creators=["One", "İki"],
            collection=CollectionInfo(
                type="album",
                name="Album | One",
                url="https://open.spotify.com/album/album-one",
            ),
            duration_ms=222_000,
            duration_formatted="03:42",
            explicit=True,
            added_at="2024-01-15T01:02:03Z",
            added_at_utc="2024-01-15T01:02:03Z",
            added_by=PublicUser(id="adder", name="Adder"),
            is_local=False,
            availability_status="playable",
        ),
        PlaylistItem(
            position=2,
            occurrence_uid="duplicate-occurrence",
            id="track-one",
            item_type="local_track",
            name=None,
            creators=[],
            duration_ms=None,
            duration_formatted=None,
            is_local=True,
            availability_status="metadata_not_found",
            warnings=["Synthetic warning", "Synthetic warning"],
        ),
        PlaylistItem(
            position=3,
            occurrence_uid="episode",
            id="episode-one",
            item_type="episode",
            name="Episode",
            creators=["Host"],
            collection=CollectionInfo(type="show", name="Example Show"),
            duration_ms=60_000,
            duration_formatted="01:00",
            is_local=False,
            availability_status="restricted",
        ),
    ]
    return PlaylistExport(
        source=SourceInfo(
            playlist_url=f"https://open.spotify.com/playlist/{PLAYLIST_ID}",
            retrieved_at="2026-07-16T21:24:00Z",
            market="TR",
        ),
        playlist=PlaylistMetadata(
            id=PLAYLIST_ID,
            url=f"https://open.spotify.com/playlist/{PLAYLIST_ID}",
            name="Liste | <script>alert(1)</script> 🎧",
            description="Line | one\n<script>unsafe</script>",
            owner=PublicUser(id="owner", name="Owner", url="https://open.spotify.com/user/owner"),
            declared_item_count=3,
            retrieved_item_count=3,
            music_track_count=1,
            episode_count=1,
            local_track_count=1,
            unavailable_item_count=1,
            other_item_count=0,
            duration=DurationSummary(
                total_duration_ms=282_000,
                total_duration_seconds=282,
                total_duration_formatted="04:42",
                items_with_duration=2,
                items_missing_duration=1,
                is_complete=False,
            ),
            estimated_creation_date="2024-01-15T01:02:03Z",
            creation_date_method="earliest_available_item_added_at",
            warnings=["Synthetic warning"],
        ),
        items=items,
        completeness=Completeness(
            expected_count=3,
            retrieved_count=3,
            parsed_count=3,
            failed_count=0,
            missing_count=0,
            repeated_page_detected=False,
            revision_consistent=True,
            is_complete=complete,
        ),
    )


def profile_discovery(*, followers_requested: bool = False, followers_complete: bool | None = None) -> ProfileDiscovery:
    follower_items = (
        [
            {
                "position": 1,
                "user_id": "follower-one",
                "display_name": "Takipçi | <b>🎵</b>",
                "url": "https://open.spotify.com/user/follower-one",
            }
        ]
        if followers_requested
        else []
    )
    return ProfileDiscovery(
        source=ProfileSourceInfo(retrieved_at="2026-07-16T21:24:00Z", market="TR"),
        profile=ProfileInfo(
            user_id="example.user",
            url="https://open.spotify.com/user/example.user",
            display_name="Example | <Profile> 🌙",
            uri="spotify:user:example.user",
            entity_type="User",
            verified=False,
            followers=SocialCount(exact_count=120),
            following=SocialCount(exact_count=85),
            public_playlist_count=1,
            owned_public_playlist_count=0,
            externally_owned_published_playlist_count=1,
        ),
        relationships=ProfileRelationships(
            public_playlists=RelationshipCollection(
                status="available", declared_count=1, retrieved_count=1, is_complete=True
            ),
            followers=RelationshipCollection(
                status="available",
                collection_requested=followers_requested,
                declared_count=1 if followers_requested else 120,
                retrieved_count=len(follower_items),
                is_complete=followers_complete,
                items=follower_items,
            ),
            following=RelationshipCollection(
                status="unavailable",
                declared_count=85,
                is_complete=False,
                warnings=["Following identities are unavailable."],
            ),
        ),
        discovery=DiscoverySummary(
            declared_playlist_count=1,
            discovered_playlist_count=1,
            is_complete=True,
            status="complete",
        ),
        playlists=[
            DiscoveredPlaylist(
                position=1,
                playlist_id=PLAYLIST_ID,
                playlist_name="Playlist | One",
                playlist_url=f"https://open.spotify.com/playlist/{PLAYLIST_ID}",
                profile_user_id="example.user",
                playlist_owner_id="another-owner",
                owned_by_profile_user=False,
                publication_relationship="published_but_owned_by_another_user",
            )
        ],
    )


def test_playlist_markdown_is_complete_escaped_deterministic_and_keeps_occurrences() -> None:
    export = playlist_export()
    first = render_playlist_markdown(export, local_cover_path="cover.webp")
    second = render_playlist_markdown(export, local_cover_path="cover.webp")
    assert first == second
    assert "![Playlist cover](cover.webp)" in first
    assert "Liste \\| &lt;script&gt;alert(1)&lt;/script&gt; 🎧" in first
    assert "<script>" not in first
    assert first.count("track-one") == 1  # only the public URL; duplicate occurrence is still a second row
    assert "| 1 |" in first and "| 2 |" in first and "| 3 |" in first
    assert "Local track" in first and "Episode" in first and "Unavailable item" in first
    assert "04:42 (partial)" in first
    assert "Estimated creation date" in first and "Exact creation date | Unavailable" in first
    assert first.count("Synthetic warning") == 1


@pytest.mark.parametrize(
    ("requested", "complete", "expected"),
    [
        (False, None, "Follower identity collection was not requested."),
        (True, True, "## Public followers"),
        (True, False, "Partial"),
    ],
)
def test_profile_markdown_follower_states_and_escaping(
    requested: bool, complete: bool | None, expected: str
) -> None:
    discovery = profile_discovery(
        followers_requested=requested,
        followers_complete=complete,
    )
    rendered = render_profile_markdown(discovery, local_image_path="profile-image.jpg")
    assert expected in rendered
    assert "![Profile image](profile-image.jpg)" in rendered
    assert "Example \\| &lt;Profile&gt; 🌙" in rendered
    assert "<b>" not in rendered
    assert "_No public biography or description was exposed._" in rendered
    assert "Published But Owned By Another User" in rendered
    if not requested:
        assert "## Public followers" not in rendered


def test_absolute_and_parent_image_paths_are_not_rendered() -> None:
    export = playlist_export()
    assert "![Playlist cover]" not in render_playlist_markdown(export, local_cover_path="/tmp/cover.jpg")
    assert "![Playlist cover]" not in render_playlist_markdown(export, local_cover_path="../cover.jpg")


def test_atomic_text_write_is_utf8_and_cleans_staging_files(tmp_path: Path) -> None:
    target = tmp_path / "rapor.md"
    write_text_data("Merhaba 🌙", target)
    assert target.read_bytes() == "Merhaba 🌙\n".encode()
    assert not list(tmp_path.glob("*.part"))


@pytest.mark.parametrize(
    "command",
    ["inspect", "i", "export", "e", "discover-profile", "dp", "export-profile", "ep", "export-file", "ef", "export-batch", "eb"],
)
def test_every_command_and_alias_exposes_readable(command: str) -> None:
    result = runner.invoke(cli.app, [command, "--help"], env={"COLUMNS": "180"})
    assert result.exit_code == 0
    assert "--readable" in result.output and "-r" in result.output


def test_inspect_readable_changes_stdout_only_when_requested(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    export = playlist_export()
    monkeypatch.setattr(cli, "_extract", lambda *args: export)
    normal = runner.invoke(cli.app, ["i", f"spotify:playlist:{PLAYLIST_ID}"])
    readable = runner.invoke(cli.app, ["i", f"spotify:playlist:{PLAYLIST_ID}", "-r"])
    assert normal.exit_code == 0 and json.loads(normal.output)["playlist_id"] == PLAYLIST_ID
    assert readable.exit_code == 0 and readable.output.startswith("# Liste")
    assert '"playlist_id"' not in readable.output


@pytest.mark.parametrize("format_name", ["json", "csv", "sqlite"])
def test_single_export_keeps_machine_format_and_adds_markdown(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    format_name: str,
) -> None:
    export = playlist_export()
    monkeypatch.setattr(cli, "_extract", lambda *args: export)
    result = runner.invoke(
        cli.app,
        ["e", f"spotify:playlist:{PLAYLIST_ID}", "-f", format_name, "-o", str(tmp_path), "--readable"],
    )
    assert result.exit_code == 0, result.output
    suffix = {"json": ".json", "csv": ".csv", "sqlite": ".sqlite3"}[format_name]
    assert list(tmp_path.glob(f"*{suffix}"))
    assert (tmp_path / "playlist-readable.md").exists()


def test_single_export_without_flag_creates_no_markdown(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(cli, "_extract", lambda *args: playlist_export())
    result = runner.invoke(cli.app, ["e", f"spotify:playlist:{PLAYLIST_ID}", "-o", str(tmp_path)])
    assert result.exit_code == 0
    assert not list(tmp_path.glob("*.md"))


def test_discover_profile_readable_stdout_and_atomic_output(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    discovery = profile_discovery()
    monkeypatch.setattr(cli, "discover_public_profile", lambda *args: discovery)
    result = runner.invoke(
        cli.app,
        ["dp", "https://open.spotify.com/user/example.user", "-r", "-o", str(tmp_path)],
    )
    assert result.exit_code == 0, result.output
    assert result.output.startswith("# Example")
    directory = tmp_path / "profiles" / "example.user"
    assert (directory / "profile.json").exists()
    assert (directory / "profile-readable.md").read_text(encoding="utf-8") == result.output
    assert not list(directory.glob("*.part"))


@pytest.mark.parametrize(
    ("command", "argument"),
    [
        ("export-profile", "https://open.spotify.com/user/example.user"),
        ("ep", "https://open.spotify.com/user/example.user"),
        ("export-batch", f"spotify:playlist:{PLAYLIST_ID}"),
        ("eb", f"spotify:playlist:{PLAYLIST_ID}"),
    ],
)
def test_batch_command_aliases_forward_readable(
    monkeypatch: pytest.MonkeyPatch,
    command: str,
    argument: str,
) -> None:
    calls: list[tuple[object, ...]] = []
    monkeypatch.setattr(cli, "_batch_common", lambda *args: calls.append(args))
    result = runner.invoke(cli.app, [command, argument, "--readable"])
    assert result.exit_code == 0, result.output
    assert calls and calls[0][-1] is True


@pytest.mark.parametrize("command", ["export-file", "ef"])
def test_file_command_aliases_forward_readable(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    command: str,
) -> None:
    source = tmp_path / "input.txt"
    source.write_text(f"spotify:playlist:{PLAYLIST_ID}\n", encoding="utf-8")
    calls: list[tuple[object, ...]] = []
    monkeypatch.setattr(cli, "_batch_common", lambda *args: calls.append(args))
    result = runner.invoke(cli.app, [command, str(source), "-r"])
    assert result.exit_code == 0, result.output
    assert calls and calls[0][-1] is True


def test_batch_readable_writes_companions_without_changing_manifest_schema(tmp_path: Path) -> None:
    inputs = parse_direct_references(
        ["https://open.spotify.com/user/example.user", f"spotify:playlist:{PLAYLIST_ID}"]
    )
    result = run_batch(
        inputs,
        BatchOptions(output=tmp_path, readable=True),
        input_type="mixed",
        discoverer=lambda *args, **kwargs: profile_discovery(),
        extractor=lambda *args: playlist_export(),
    )
    assert (tmp_path / "batch-readable.md").exists()
    assert (tmp_path / "profiles" / "example.user" / "profile-readable.md").exists()
    reports = list((tmp_path / "playlists").glob("*/playlist-readable.md"))
    assert len(reports) == 1
    manifest = json.loads(result.manifest_path.read_text(encoding="utf-8"))
    assert set(manifest["playlists"][0]["output_files"]) == {"json", "csv", "sqlite", "cover"}
    batch_report = render_batch_markdown(result.manifest)
    assert "# Spotify Public Export Report" in batch_report


def test_readable_output_does_not_emit_credential_material() -> None:
    rendered = render_playlist_markdown(playlist_export()) + render_profile_markdown(profile_discovery())
    for forbidden in (
        "Authorization:",
        "Bearer ",
        "client-token",
        "Cookie:",
        "captured request headers",
        "anonymous_session_credentials",
    ):
        assert forbidden not in rendered


def test_renderers_do_not_mutate_models() -> None:
    export = playlist_export()
    discovery = profile_discovery(followers_requested=True, followers_complete=True)
    before_export = export.model_dump(mode="json")
    before_discovery = discovery.model_dump(mode="json")
    render_playlist_markdown(export)
    render_profile_markdown(discovery)
    assert export.model_dump(mode="json") == before_export
    assert discovery.model_dump(mode="json") == before_discovery


def test_readable_permission_error_is_friendly_without_traceback(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr(cli, "_extract", lambda *args: playlist_export())
    monkeypatch.setattr(
        cli,
        "write_text_data",
        lambda *args: (_ for _ in ()).throw(PermissionError("synthetic denied")),
    )
    result = runner.invoke(
        cli.app,
        ["e", f"spotify:playlist:{PLAYLIST_ID}", "-o", str(tmp_path), "-r"],
    )
    assert result.exit_code == 1
    assert "Error: synthetic denied" in result.output
    assert "Check the output path" in result.output
    assert "Traceback" not in result.output
