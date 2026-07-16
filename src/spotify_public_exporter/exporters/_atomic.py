"""Cross-platform atomic output staging."""

from __future__ import annotations

import os
import json
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator


@contextmanager
def atomic_output_path(target: Path) -> Iterator[Path]:
    """Yield a sibling temporary path and replace target only on success."""

    target.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{target.stem}-",
        suffix=".part",
        dir=target.parent,
    )
    os.close(descriptor)
    temporary = Path(temporary_name)
    try:
        yield temporary
        temporary.replace(target)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def write_json_data(value: object, target: Path) -> Path:
    """Atomically write a JSON-serializable value as UTF-8."""

    with atomic_output_path(target) as temporary:
        temporary.write_text(
            json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    return target


def write_text_data(value: str, target: Path) -> Path:
    """Atomically write UTF-8 text, ending the file with one newline."""

    normalized = value.rstrip("\n") + "\n"
    with atomic_output_path(target) as temporary:
        temporary.write_text(normalized, encoding="utf-8")
    return target
