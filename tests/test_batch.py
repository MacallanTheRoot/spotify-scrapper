from __future__ import annotations

import csv
import json
import sqlite3
from pathlib import Path

import pytest

from spotify_public_exporter.batch import BatchOptions, run_batch
from spotify_public_exporter.errors import PlaylistUnavailableError, ProfileDiscoveryError
from spotify_public_exporter.extractor import PaginationState, _build_export
from spotify_public_exporter.input import parse_playlist_reference
from spotify_public_exporter.input_file import merge_parsed_inputs, parse_direct_references, parse_input_file
from spotify_public_exporter.profile_models import (
    DiscoveredPlaylist,
    DiscoverySummary,
    ProfileDiscovery,
    ProfileInfo,
    ProfileSourceInfo,
)


P1 = "0fRJ2lbuhL4vGXl48rI3ln"
P2 = "62Z4E9BggwmqA9xXr7TKj7"


def _export(playlist_id: str, *, complete: bool = True):
    reference = parse_playlist_reference(f"spotify:playlist:{playlist_id}")
    node = {
        "name": "Unicode Liste 🎵",
        "revisionId": "rev",
        "content": {},
        "images": {"items": []},
        "ownerV2": {"data": {"id": "owner", "uri": "spotify:user:owner"}},
    }
    result = _build_export(
        reference,
        node,
        PaginationState(expected_count=0, observed_revisions={"rev"}),
        "ZZ",
    )
    result.completeness.is_complete = complete
    return result


def _discovery(user_id: str, playlist_ids: list[str], status: str = "complete") -> ProfileDiscovery:
    return ProfileDiscovery(
        source=ProfileSourceInfo(retrieved_at="2026-01-01T00:00:00Z"),
        profile=ProfileInfo(user_id=user_id, url=f"https://open.spotify.com/user/{user_id}"),
        discovery=DiscoverySummary(
            declared_playlist_count=len(playlist_ids),
            discovered_playlist_count=len(playlist_ids),
            is_complete=status == "complete",
            status=status,
        ),
        playlists=[
            DiscoveredPlaylist(
                position=position,
                playlist_id=playlist_id,
                playlist_url=f"https://open.spotify.com/playlist/{playlist_id}",
                profile_user_id=user_id,
            )
            for position, playlist_id in enumerate(playlist_ids, 1)
        ],
    )


def test_batch_continues_after_playlist_failure_and_writes_manifest(tmp_path: Path) -> None:
    inputs = parse_direct_references([f"spotify:playlist:{P1}", f"spotify:playlist:{P2}"])

    def extractor(value: str, _options: object):
        if P1 in value:
            raise PlaylistUnavailableError("fixture unavailable")
        return _export(P2)

    result = run_batch(inputs, BatchOptions(output=tmp_path), input_type="direct", extractor=extractor)
    assert result.exit_code == 1
    assert result.manifest.batch.failed_playlist_count == 1
    assert result.manifest.batch.successful_playlist_count == 1
    assert result.manifest_path.exists()
    assert json.loads(result.manifest_path.read_text(encoding="utf-8"))["batch"]["failed_playlist_count"] == 1


def test_manifest_exists_when_profile_discovery_fails_before_extraction(tmp_path: Path) -> None:
    inputs = parse_direct_references(["https://open.spotify.com/user/missing"])

    def discoverer(*args: object, **kwargs: object):
        raise ProfileDiscoveryError("missing profile")

    result = run_batch(
        inputs,
        BatchOptions(output=tmp_path),
        input_type="profile",
        discoverer=discoverer,
    )
    assert result.exit_code == 1
    assert result.manifest.profiles[0].status == "failed"
    assert result.manifest_path.exists()
    assert not list(tmp_path.glob("*.part"))


@pytest.mark.parametrize(
    ("complete", "raises", "expected"),
    [(True, False, 0), (False, False, 2), (True, True, 1)],
)
def test_batch_exit_codes(tmp_path: Path, complete: bool, raises: bool, expected: int) -> None:
    inputs = parse_direct_references([f"spotify:playlist:{P1}"])

    def extractor(*args: object):
        if raises:
            raise PlaylistUnavailableError("failed")
        return _export(P1, complete=complete)

    result = run_batch(inputs, BatchOptions(output=tmp_path), input_type="direct", extractor=extractor)
    assert result.exit_code == expected


def test_fail_fast_stops_after_first_playlist_failure(tmp_path: Path) -> None:
    inputs = parse_direct_references([f"spotify:playlist:{P1}", f"spotify:playlist:{P2}"])
    calls: list[str] = []

    def extractor(value: str, _options: object):
        calls.append(value)
        raise PlaylistUnavailableError("failed")

    result = run_batch(
        inputs,
        BatchOptions(output=tmp_path, continue_on_error=False),
        input_type="direct",
        extractor=extractor,
    )
    assert len(calls) == 1
    assert result.manifest.batch.failed_playlist_count == 1


def test_same_playlist_from_file_direct_and_multiple_profiles_keeps_all_sources(tmp_path: Path) -> None:
    file = tmp_path / "input.txt"
    file.write_text(
        f"https://open.spotify.com/user/one\nspotify:playlist:{P1}\n"
        "https://open.spotify.com/user/two\n",
        encoding="utf-8",
    )
    inputs = merge_parsed_inputs(
        parse_input_file(file), parse_direct_references([f"spotify:playlist:{P1}"])
    )

    def discoverer(url: str, _options: object):
        return _discovery(url.rsplit("/", 1)[-1], [P1])

    result = run_batch(
        inputs,
        BatchOptions(output=tmp_path / "out"),
        input_type="mixed",
        discoverer=discoverer,
        extractor=lambda *args: _export(P1),
    )
    sources = result.manifest.playlists[0].sources
    assert [source.source_type for source in sources] == [
        "input_file",
        "direct_cli",
        "profile_discovery",
        "profile_discovery",
    ]
    assert {source.profile_user_id for source in sources if source.profile_user_id} == {"one", "two"}
    assert result.manifest.batch.unique_playlist_count == 1
    assert result.manifest.comparison is not None
    assert result.manifest.comparison["ids_present_in_both"] == [P1]


def test_all_formats_have_consistent_zero_occurrence_counts_and_paths(tmp_path: Path) -> None:
    inputs = parse_direct_references([f"spotify:playlist:{P1}"])
    result = run_batch(
        inputs,
        BatchOptions(output=tmp_path, format="all"),
        input_type="direct",
        extractor=lambda *args: _export(P1),
    )
    record = result.manifest.playlists[0]
    json_path = Path(record.output_files.json_file or "")
    csv_path = Path(record.output_files.csv_file or "")
    sqlite_path = Path(record.output_files.sqlite_file or "")
    assert json.loads(json_path.read_text(encoding="utf-8"))["playlist"]["retrieved_item_count"] == 0
    with csv_path.open(encoding="utf-8", newline="") as stream:
        assert list(csv.DictReader(stream)) == []
    with sqlite3.connect(sqlite_path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM items").fetchone()[0] == 0
    assert json_path.parent.name.endswith(P1)
    manifest_json = json.loads(result.manifest_path.read_text(encoding="utf-8"))
    assert set(manifest_json["playlists"][0]["output_files"]) == {"json", "csv", "sqlite", "cover"}


def test_profile_output_uses_profiles_directory(tmp_path: Path) -> None:
    inputs = parse_direct_references(["https://open.spotify.com/user/user.one"])
    result = run_batch(
        inputs,
        BatchOptions(output=tmp_path),
        input_type="profile",
        discoverer=lambda *args, **kwargs: _discovery("user.one", []),
    )
    assert Path(result.manifest.profiles[0].output_file or "").relative_to(tmp_path).parts == (
        "profiles", "user.one", "profile.json"
    )


def test_profile_manifest_fields_and_image_failure_are_independent(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    inputs = parse_direct_references(["https://open.spotify.com/user/user.one"])

    def fail_image(discovery: ProfileDiscovery, root: Path, options: object) -> None:
        discovery.profile.image.download_requested = True
        discovery.profile.image.warning = "synthetic image failure"

    monkeypatch.setattr("spotify_public_exporter.batch.download_profile_image", fail_image)
    result = run_batch(
        inputs,
        BatchOptions(output=tmp_path, download_profile_image=True),
        input_type="profile",
        discoverer=lambda *args, **kwargs: _discovery("user.one", []),
    )
    record = result.manifest.profiles[0]
    assert result.exit_code == 0
    assert record.profile_metadata_status == "success"
    assert record.playlist_discovery_status == "complete"
    assert record.profile_image_download_requested is True
    assert record.profile_image_downloaded is False
    assert record.profile_image_warning == "synthetic image failure"
    assert record.profile_output_file == record.output_file
    assert result.manifest.schema_version == "1.1"
    assert not list(tmp_path.rglob("*.part"))
