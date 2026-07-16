from __future__ import annotations

from pathlib import Path

from spotify_public_exporter.input_file import merge_parsed_inputs, parse_direct_references, parse_input_file


P1 = "0fRJ2lbuhL4vGXl48rI3ln"
P2 = "62Z4E9BggwmqA9xXr7TKj7"


def test_mixed_utf8_file_labels_comments_duplicates_and_warnings(tmp_path: Path) -> None:
    path = tmp_path / "playlists"
    path.write_text(
        "# ignored\n\n"
        "Playlist Güney: https://open.spotify.com/playlist/" + P1 + "?si=x\n"
        "PLaylist duplicate: spotify:playlist:" + P1 + "\n"
        "profile: https://open.spotify.com/user/profile.one?utm_source=test\n"
        "profil urlsi: https://open.spotify.com/user/profile.two\n"
        "https://open.spotify.com/user/profile.two\n"
        "see https://example.com/not-spotify\n"
        "bad https://open.spotify.com/album/" + P2 + "\n",
        encoding="utf-8",
    )
    result = parse_input_file(path)
    assert list(result.playlists) == [P1]
    assert list(result.profiles) == ["profile.one", "profile.two"]
    assert result.playlists[P1][1][0].input_label == "Güney"
    assert result.duplicate_playlist_entries == 1
    assert result.duplicate_profile_entries == 1
    assert result.tracking_parameters_removed == 2
    assert result.profile_urls_normalized == 1
    assert result.invalid_lines == [8, 9]
    assert all("Line" in warning for warning in result.warnings)


def test_urls_anywhere_and_source_line_numbers(tmp_path: Path) -> None:
    path = tmp_path / "input.txt"
    path.write_text(f"name before https://open.spotify.com/playlist/{P1} words after\n", encoding="utf-8")
    result = parse_input_file(path)
    source = result.playlists[P1][1][0]
    assert source.line == 1
    assert source.input_label == "name before"


def test_multiple_profiles_and_input_order(tmp_path: Path) -> None:
    path = tmp_path / "input.txt"
    path.write_text(
        "https://open.spotify.com/user/first\n"
        f"spotify:playlist:{P2}\n"
        "https://open.spotify.com/user/second\n",
        encoding="utf-8",
    )
    result = parse_input_file(path)
    assert list(result.profiles) == ["first", "second"]
    assert list(result.playlists) == [P2]


def test_same_playlist_keeps_file_and_direct_provenance(tmp_path: Path) -> None:
    path = tmp_path / "input.txt"
    path.write_text(f"spotify:playlist:{P1}\n", encoding="utf-8")
    merged = merge_parsed_inputs(
        parse_input_file(path), parse_direct_references([f"spotify:playlist:{P1}"])
    )
    assert [source.source_type for source in merged.playlists[P1][1]] == [
        "input_file",
        "direct_cli",
    ]
