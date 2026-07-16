"""Safe, deterministic output filename helpers."""

from __future__ import annotations

import unicodedata
from pathlib import Path


_WINDOWS_INVALID = frozenset('<>:"/\\|?*')
_WINDOWS_RESERVED = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{number}" for number in range(1, 10)),
    *(f"LPT{number}" for number in range(1, 10)),
}


def sanitize_filename(value: str | None, fallback: str = "playlist", maximum: int = 80) -> str:
    """Return one component valid on Linux and supported Windows versions."""

    normalized = unicodedata.normalize("NFC", value or "")
    characters: list[str] = []
    previous_was_separator = False
    for character in normalized:
        invalid = character in _WINDOWS_INVALID or ord(character) < 32 or character.isspace()
        if invalid:
            if characters and not previous_was_separator:
                characters.append("-")
            previous_was_separator = True
            continue
        characters.append(character)
        previous_was_separator = False
    cleaned = "".join(characters).strip(" .-_")
    cleaned = cleaned[:maximum].rstrip(" .")
    if not cleaned:
        cleaned = fallback
    # Windows reserves these basenames even when an extension is present.
    if cleaned.split(".", 1)[0].upper() in _WINDOWS_RESERVED:
        cleaned = f"_{cleaned}"
    return cleaned[:maximum].rstrip(" .") or fallback


def playlist_stem(name: str | None, playlist_id: str) -> str:
    return f"{sanitize_filename(name)}-{sanitize_filename(playlist_id, 'unknown-id', 64)}"


def unique_path(directory: Path, stem: str, suffix: str) -> Path:
    """Choose a non-colliding path using Windows-style case folding everywhere."""

    directory.mkdir(parents=True, exist_ok=True)
    existing = {entry.name.casefold() for entry in directory.iterdir()}
    candidate = directory / f"{stem}{suffix}"
    number = 2
    while candidate.name.casefold() in existing:
        candidate = directory / f"{stem}-{number}{suffix}"
        number += 1
    return candidate
