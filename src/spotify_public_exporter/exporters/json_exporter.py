"""UTF-8 JSON export."""

from __future__ import annotations

from pathlib import Path

from ..models import PlaylistExport
from ._atomic import atomic_output_path


def write_json(export: PlaylistExport, path: Path) -> Path:
    with atomic_output_path(path) as temporary:
        temporary.write_text(export.model_dump_json(indent=2) + "\n", encoding="utf-8")
    return path
