import base64
import json

import pytest

from spotify_public_exporter.embedded import decode_base64_json
from spotify_public_exporter.errors import SpotifyResponseError


def test_embedded_data_parsing() -> None:
    encoded = base64.b64encode(json.dumps({"market": "ZZ"}).encode()).decode().rstrip("=")
    assert decode_base64_json(encoded) == {"market": "ZZ"}


@pytest.mark.parametrize("value", ["not base64!", base64.b64encode(b"[]").decode()])
def test_embedded_data_structure_change(value: str) -> None:
    with pytest.raises(SpotifyResponseError):
        decode_base64_json(value)

