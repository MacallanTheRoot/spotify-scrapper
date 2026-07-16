from __future__ import annotations

import json
from pathlib import Path

import pytest


@pytest.fixture
def item_fixture() -> list[dict]:
    path = Path(__file__).parent / "fixtures" / "playlist_items.json"
    return json.loads(path.read_text(encoding="utf-8"))

