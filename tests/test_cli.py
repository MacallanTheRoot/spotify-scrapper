from pathlib import Path
from types import SimpleNamespace

import pytest
from typer.testing import CliRunner

import spotify_public_exporter.cli as cli
from spotify_public_exporter.errors import InvalidPlaylistInputError
from spotify_public_exporter.extractor import PaginationState, _build_export
from spotify_public_exporter.input import parse_playlist_reference


runner = CliRunner()


@pytest.fixture
def empty_export():
    reference = parse_playlist_reference("spotify:playlist:4ANVDtJVtVMVc2Nk79VU1M")
    node = {"name": "Fixture", "revisionId": "rev", "content": {}, "images": {"items": []}}
    return _build_export(reference, node, PaginationState(expected_count=0, observed_revisions={"rev"}), "ZZ")


@pytest.mark.parametrize(
    ("format_name", "suffix"),
    [("json", ".json"), ("csv", ".csv"), ("sqlite", ".sqlite3")],
)
def test_cli_export_formats(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    empty_export: object,
    format_name: str,
    suffix: str,
) -> None:
    monkeypatch.setattr(cli, "_extract", lambda *args: empty_export)
    result = runner.invoke(
        cli.app,
        [
            "export",
            "spotify:playlist:4ANVDtJVtVMVc2Nk79VU1M",
            "--format",
            format_name,
            "--output",
            str(tmp_path),
        ],
    )
    assert result.exit_code == 0, result.output
    assert len(list(tmp_path.glob(f"*{suffix}"))) == 1


@pytest.mark.parametrize(
    "command",
    ["discover-profile", "export-profile", "export-file", "export-batch"],
)
def test_new_cli_commands_have_help(command: str) -> None:
    result = runner.invoke(cli.app, [command, "--help"])
    assert result.exit_code == 0, result.output


def test_batch_continue_and_fail_fast_are_mutually_exclusive_boolean_flags() -> None:
    result = runner.invoke(cli.app, ["export-profile", "--help"], env={"COLUMNS": "180"})
    assert "--continue-on-error" in result.output
    assert "--fail-fast" in result.output


def test_root_help_contains_aliases_examples_and_public_metadata_scope() -> None:
    result = runner.invoke(cli.app, ["--help"], env={"COLUMNS": "180"})
    assert result.exit_code == 0
    for command in ("inspect", "i", "export", "e", "discover-profile", "dp", "export-profile", "ep", "export-file", "ef", "export-batch", "eb"):
        assert command in result.output
    assert "spe i https://open.spotify.com/playlist/PLAYLIST_ID" in result.output
    assert "spe ep https://open.spotify.com/user/USER_ID" in result.output
    assert "spe ef playlists.txt" in result.output
    assert "No Spotify login or OAuth is required" in result.output
    assert "Only public metadata is processed" in result.output


def test_version_uses_installed_package_metadata() -> None:
    result = runner.invoke(cli.app, ["--version"])
    assert result.exit_code == 0
    assert result.output.strip() == cli._package_version()


@pytest.mark.parametrize("command", ["inspect", "i"])
def test_inspect_long_and_alias_reach_same_service(
    monkeypatch: pytest.MonkeyPatch, empty_export: object, command: str
) -> None:
    calls: list[tuple[str, bool, bool]] = []
    monkeypatch.setattr(
        cli,
        "_extract",
        lambda value, headed, verbose: calls.append((value, headed, verbose)) or empty_export,
    )
    result = runner.invoke(cli.app, [command, "spotify:playlist:4ANVDtJVtVMVc2Nk79VU1M"])
    assert result.exit_code == 0, result.output
    assert calls == [("spotify:playlist:4ANVDtJVtVMVc2Nk79VU1M", False, False)]


@pytest.mark.parametrize("command", ["export", "e"])
def test_export_long_and_alias_reach_same_service(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, empty_export: object, command: str
) -> None:
    calls: list[tuple[str, bool, bool]] = []
    monkeypatch.setattr(
        cli,
        "_extract",
        lambda value, headed, verbose: calls.append((value, headed, verbose)) or empty_export,
    )
    result = runner.invoke(
        cli.app,
        [command, "spotify:playlist:4ANVDtJVtVMVc2Nk79VU1M", "-o", str(tmp_path)],
    )
    assert result.exit_code == 0, result.output
    assert calls == [("spotify:playlist:4ANVDtJVtVMVc2Nk79VU1M", False, False)]


@pytest.mark.parametrize("command", ["discover-profile", "dp"])
def test_discover_profile_long_and_alias_reach_same_service(
    monkeypatch: pytest.MonkeyPatch, command: str
) -> None:
    calls: list[tuple[str, object]] = []
    fake = SimpleNamespace(
        model_dump=lambda **kwargs: {"profile": {"user_id": "fixture"}},
        profile=SimpleNamespace(user_id="fixture"),
        discovery=SimpleNamespace(is_complete=True),
    )
    monkeypatch.setattr(
        cli,
        "discover_public_profile",
        lambda value, options: calls.append((value, options)) or fake,
    )
    result = runner.invoke(cli.app, [command, "https://open.spotify.com/user/fixture"])
    assert result.exit_code == 0, result.output
    assert calls[0][0] == "https://open.spotify.com/user/fixture"


@pytest.mark.parametrize(
    ("long_name", "alias", "argument"),
    [
        ("export-profile", "ep", "https://open.spotify.com/user/fixture"),
        ("export-batch", "eb", "spotify:playlist:4ANVDtJVtVMVc2Nk79VU1M"),
    ],
)
def test_batch_long_and_alias_reach_same_service(
    monkeypatch: pytest.MonkeyPatch,
    long_name: str,
    alias: str,
    argument: str,
) -> None:
    calls: list[tuple[object, ...]] = []
    monkeypatch.setattr(cli, "_batch_common", lambda *args: calls.append(args))
    for command in (long_name, alias):
        result = runner.invoke(cli.app, [command, argument])
        assert result.exit_code == 0, result.output
    assert len(calls) == 2
    assert calls[0][1:] == calls[1][1:]


def test_export_file_long_and_alias_reach_same_service(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    source = tmp_path / "playlists.txt"
    source.write_text("spotify:playlist:4ANVDtJVtVMVc2Nk79VU1M\n", encoding="utf-8")
    calls: list[tuple[object, ...]] = []
    monkeypatch.setattr(cli, "_batch_common", lambda *args: calls.append(args))
    for command in ("export-file", "ef"):
        result = runner.invoke(cli.app, [command, str(source)])
        assert result.exit_code == 0, result.output
    assert len(calls) == 2
    assert calls[0][1:] == calls[1][1:]


def test_short_export_options_match_long_behavior(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, empty_export: object
) -> None:
    calls: list[tuple[bool, bool]] = []
    cover_calls: list[Path] = []
    monkeypatch.setattr(
        cli,
        "_extract",
        lambda value, headed, verbose: calls.append((headed, verbose)) or empty_export,
    )
    monkeypatch.setattr(
        cli,
        "download_playlist_cover",
        lambda export, output, options: cover_calls.append(output),
    )
    result = runner.invoke(
        cli.app,
        [
            "e",
            "spotify:playlist:4ANVDtJVtVMVc2Nk79VU1M",
            "-f", "json", "-o", str(tmp_path), "-c", "-H", "-v",
        ],
    )
    assert result.exit_code == 0, result.output
    assert calls == [(True, True)]
    assert cover_calls == [tmp_path.resolve()]


def test_short_batch_options_include_fail_fast(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    source = tmp_path / "playlists.txt"
    source.write_text("spotify:playlist:4ANVDtJVtVMVc2Nk79VU1M\n", encoding="utf-8")
    calls: list[tuple[object, ...]] = []
    monkeypatch.setattr(cli, "_batch_common", lambda *args: calls.append(args))
    result = runner.invoke(
        cli.app,
        ["ef", str(source), "-f", "csv", "-o", str(tmp_path / "out"), "-c", "-H", "-x", "-v"],
    )
    assert result.exit_code == 0, result.output
    assert calls[0][2] == tmp_path / "out"
    assert calls[0][3] is cli.BatchOutputFormat.csv
    assert calls[0][4] is True
    assert calls[0][5] is False
    assert calls[0][6] is True
    assert calls[0][9] is True


def test_missing_file_is_friendly_without_traceback(tmp_path: Path) -> None:
    result = runner.invoke(cli.app, ["ef", str(tmp_path / "missing.txt")])
    assert result.exit_code == 1
    assert "Error: Input file not found" in result.output
    assert "Check the file path" in result.output
    assert "Traceback" not in result.output


def test_invalid_url_is_friendly_without_traceback() -> None:
    result = runner.invoke(cli.app, ["i", "https://example.com/not-spotify"])
    assert result.exit_code == 1
    assert "Error:" in result.output
    assert "supported public Spotify playlist or profile URL" in result.output
    assert "Traceback" not in result.output


def test_verbose_error_has_diagnostics_without_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        cli,
        "_extract",
        lambda *args: (_ for _ in ()).throw(InvalidPlaylistInputError("sanitized fixture error")),
    )
    result = runner.invoke(
        cli.app,
        ["i", "spotify:playlist:4ANVDtJVtVMVc2Nk79VU1M", "-v"],
    )
    assert result.exit_code == 1
    assert "Traceback" in result.output
    assert "sanitized fixture error" in result.output
    lowered = result.output.lower()
    assert "bearer " not in lowered
    assert "client-token" not in lowered
    assert "cookie:" not in lowered


def test_empty_batch_input_is_an_error_without_traceback() -> None:
    result = runner.invoke(cli.app, ["eb", "https://example.com/not-spotify"])
    assert result.exit_code == 1
    assert "Empty batch input" in result.output
    assert "Traceback" not in result.output


def test_invalid_format_is_a_concise_typer_error() -> None:
    result = runner.invoke(
        cli.app,
        ["e", "spotify:playlist:4ANVDtJVtVMVc2Nk79VU1M", "-f", "yaml"],
    )
    assert result.exit_code == 2
    assert "Invalid value" in result.output
    assert "Traceback" not in result.output


def _profile_cli_fixture() -> SimpleNamespace:
    image = SimpleNamespace(
        selected_source_url="https://i.scdn.co/avatar",
        download_requested=False,
        downloaded=False,
        local_path=None,
    )
    profile = SimpleNamespace(
        user_id="fixture",
        display_name="Fixture Profile",
        followers=SimpleNamespace(exact_count=32),
        following=SimpleNamespace(exact_count=54),
        public_playlist_count=12,
        description=None,
        image=image,
    )
    followers = SimpleNamespace(
        collection_requested=False, retrieved_count=0, is_complete=None
    )
    relationships = SimpleNamespace(
        followers=followers, following=SimpleNamespace(status="unavailable")
    )
    fixture = SimpleNamespace(
        profile=profile,
        relationships=relationships,
        discovery=SimpleNamespace(is_complete=True, status="complete"),
    )
    fixture.model_dump = lambda **kwargs: {
        "schema_version": "1.1",
        "profile": {
            "user_id": profile.user_id,
            "image": {"local_path": profile.image.local_path},
        },
    }
    return fixture


def test_dp_default_does_not_create_an_output_directory(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.chdir(tmp_path)
    fixture = _profile_cli_fixture()
    options_seen: list[object] = []
    monkeypatch.setattr(
        cli,
        "discover_public_profile",
        lambda value, options: options_seen.append(options) or fixture,
    )
    result = runner.invoke(cli.app, ["dp", "https://open.spotify.com/user/fixture"])
    assert result.exit_code == 0, result.output
    assert not (tmp_path / "exports").exists()
    assert options_seen[0].include_followers is False


def test_dp_profile_image_uses_exports_fallback_and_portable_path(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.chdir(tmp_path)
    fixture = _profile_cli_fixture()
    roots: list[Path] = []
    monkeypatch.setattr(cli, "discover_public_profile", lambda *args: fixture)

    def fake_download(result: object, root: Path, options: object) -> None:
        roots.append(root)
        result.profile.image.download_requested = True
        result.profile.image.downloaded = True
        result.profile.image.local_path = "profiles/fixture/profile-image.jpg"

    monkeypatch.setattr(cli, "download_profile_image", fake_download)
    result = runner.invoke(
        cli.app, ["dp", "https://open.spotify.com/user/fixture", "-P"]
    )
    assert result.exit_code == 0, result.output
    assert roots == [(tmp_path / "exports").resolve()]
    assert "profiles/fixture/profile-image.jpg" in result.output


def test_dp_include_followers_and_max_are_forwarded(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixture = _profile_cli_fixture()
    fixture.relationships.followers.is_complete = True
    seen: list[object] = []
    monkeypatch.setattr(
        cli, "discover_public_profile", lambda value, options: seen.append(options) or fixture
    )
    result = runner.invoke(
        cli.app,
        [
            "dp",
            "https://open.spotify.com/user/fixture",
            "--include-followers",
            "--max-followers",
            "37",
            "-s",
        ],
    )
    assert result.exit_code == 0, result.output
    assert seen[0].include_followers is True
    assert seen[0].maximum_followers == 37
    assert '"profile": "Fixture Profile"' in result.output


def test_batch_profile_image_and_cover_options_are_independent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[object, ...]] = []
    monkeypatch.setattr(cli, "_batch_common", lambda *args: calls.append(args))
    result = runner.invoke(
        cli.app,
        ["ep", "https://open.spotify.com/user/fixture", "-P"],
    )
    assert result.exit_code == 0, result.output
    assert calls[0][6] is False  # playlist covers
    assert calls[0][10] is True  # profile image
    calls.clear()
    result = runner.invoke(
        cli.app,
        ["ep", "https://open.spotify.com/user/fixture", "-c"],
    )
    assert result.exit_code == 0, result.output
    assert calls[0][6] is True
    assert calls[0][10] is False


@pytest.mark.parametrize(
    ("exit_code", "message"),
    [(1, "One or more batch operations failed"), (2, "batch contains partial results")],
)
def test_failed_and_partial_batch_messages_are_actionable(
    monkeypatch: pytest.MonkeyPatch, exit_code: int, message: str
) -> None:
    summary = SimpleNamespace(
        profile_count=0,
        unique_playlist_count=1,
        duplicate_playlist_ids_removed=0,
        successful_playlist_count=0,
        partial_playlist_count=int(exit_code == 2),
        failed_playlist_count=int(exit_code == 1),
        cover_download_success_count=0,
        cover_download_failure_count=0,
    )
    result_object = SimpleNamespace(
        manifest=SimpleNamespace(batch=summary, profiles=[]),
        manifest_path=Path("exports/batch-manifest.json"),
        exit_code=exit_code,
    )
    monkeypatch.setattr(cli, "run_batch", lambda *args, **kwargs: result_object)
    result = runner.invoke(
        cli.app,
        ["eb", "spotify:playlist:4ANVDtJVtVMVc2Nk79VU1M"],
    )
    assert result.exit_code == exit_code
    assert message in result.output
    assert "batch-manifest.json" in result.output
    assert "Traceback" not in result.output
