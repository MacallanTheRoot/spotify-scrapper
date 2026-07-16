"""UTF-8 batch-input parsing with normalized references and line provenance."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from .errors import InputFileError, InvalidPlaylistInputError, InvalidProfileInputError
from .input import PlaylistReference, parse_playlist_reference
from .profile_input import ProfileReference, parse_profile_reference
from .profile_models import ProvenanceSource


_SPOTIFY_URL = re.compile(r"https://open\.spotify\.com/[^\s]+", re.IGNORECASE)
_SPOTIFY_URI = re.compile(r"spotify:playlist:[A-Za-z0-9]+", re.IGNORECASE)
_OTHER_URL = re.compile(r"https?://[^\s]+", re.IGNORECASE)
_PREFIX = re.compile(r"^(?:playlist|profile|profil\s+urlsi)\b\s*", re.IGNORECASE)


@dataclass(slots=True)
class ParsedBatchInput:
    playlists: dict[str, tuple[PlaylistReference, list[ProvenanceSource]]] = field(default_factory=dict)
    profiles: dict[str, tuple[ProfileReference, list[ProvenanceSource]]] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    invalid_lines: list[int] = field(default_factory=list)
    duplicate_playlist_entries: int = 0
    duplicate_profile_entries: int = 0
    tracking_parameters_removed: int = 0
    profile_urls_normalized: int = 0


def _label(line: str, start: int) -> str | None:
    value = line[:start].strip().rstrip(":").strip()
    value = _PREFIX.sub("", value).strip().rstrip(":").strip()
    return value or None


def _trim_candidate(value: str) -> str:
    return value.rstrip(",;.)]}>\"'")


def parse_input_file(path: Path) -> ParsedBatchInput:
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError) as exc:
        raise InputFileError(f"Could not read UTF-8 input file: {type(exc).__name__}: {exc}") from exc
    result = ParsedBatchInput()
    resolved = str(path.resolve())
    for line_number, raw_line in enumerate(lines, 1):
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        matches = sorted(
            [*_SPOTIFY_URL.finditer(raw_line), *_SPOTIFY_URI.finditer(raw_line)],
            key=lambda match: match.start(),
        )
        if not matches:
            unrelated = _OTHER_URL.search(raw_line)
            message = "unrelated URL ignored" if unrelated else "no supported Spotify reference found"
            result.warnings.append(f"Line {line_number}: {message}.")
            result.invalid_lines.append(line_number)
            continue
        accepted = False
        for match in matches:
            candidate = _trim_candidate(match.group(0))
            label = _label(raw_line, match.start())
            provenance = ProvenanceSource(
                source_type="input_file", file=resolved, line=line_number, input_label=label
            )
            try:
                if candidate.lower().startswith("spotify:playlist:") or "/playlist/" in candidate:
                    reference = parse_playlist_reference(candidate)
                    if urlsplit(candidate).query or urlsplit(candidate).fragment:
                        result.tracking_parameters_removed += 1
                    if reference.id in result.playlists:
                        result.duplicate_playlist_entries += 1
                        result.playlists[reference.id][1].append(provenance)
                    else:
                        result.playlists[reference.id] = (reference, [provenance])
                    accepted = True
                elif "/user/" in candidate:
                    reference = parse_profile_reference(candidate)
                    if candidate != reference.url:
                        result.profile_urls_normalized += 1
                    if urlsplit(candidate).query or urlsplit(candidate).fragment:
                        result.tracking_parameters_removed += 1
                    if reference.user_id in result.profiles:
                        result.duplicate_profile_entries += 1
                        result.profiles[reference.user_id][1].append(provenance)
                    else:
                        result.profiles[reference.user_id] = (reference, [provenance])
                    accepted = True
                else:
                    raise InvalidPlaylistInputError("Unsupported Spotify URL type")
            except (InvalidPlaylistInputError, InvalidProfileInputError) as exc:
                result.warnings.append(f"Line {line_number}: {exc}")
        if not accepted:
            result.invalid_lines.append(line_number)
    return result


def parse_direct_references(values: list[str]) -> ParsedBatchInput:
    result = ParsedBatchInput()
    for position, value in enumerate(values, 1):
        source = ProvenanceSource(source_type="direct_cli", argument_position=position)
        try:
            if value.strip().lower().startswith("spotify:playlist:") or "/playlist/" in value:
                reference = parse_playlist_reference(value)
                if reference.id in result.playlists:
                    result.duplicate_playlist_entries += 1
                    result.playlists[reference.id][1].append(source)
                else:
                    result.playlists[reference.id] = (reference, [source])
            else:
                profile = parse_profile_reference(value)
                if profile.user_id in result.profiles:
                    result.duplicate_profile_entries += 1
                    result.profiles[profile.user_id][1].append(source)
                else:
                    result.profiles[profile.user_id] = (profile, [source])
        except (InvalidPlaylistInputError, InvalidProfileInputError) as exc:
            result.warnings.append(f"Argument {position}: {exc}")
    return result


def merge_parsed_inputs(*inputs: ParsedBatchInput) -> ParsedBatchInput:
    merged = ParsedBatchInput()
    for source in inputs:
        merged.warnings.extend(source.warnings)
        merged.invalid_lines.extend(source.invalid_lines)
        merged.duplicate_playlist_entries += source.duplicate_playlist_entries
        merged.duplicate_profile_entries += source.duplicate_profile_entries
        merged.tracking_parameters_removed += source.tracking_parameters_removed
        merged.profile_urls_normalized += source.profile_urls_normalized
        for playlist_id, (reference, provenance) in source.playlists.items():
            if playlist_id in merged.playlists:
                merged.duplicate_playlist_entries += 1
                merged.playlists[playlist_id][1].extend(provenance)
            else:
                merged.playlists[playlist_id] = (reference, list(provenance))
        for user_id, (reference, provenance) in source.profiles.items():
            if user_id in merged.profiles:
                merged.duplicate_profile_entries += 1
                merged.profiles[user_id][1].extend(provenance)
            else:
                merged.profiles[user_id] = (reference, list(provenance))
    return merged
