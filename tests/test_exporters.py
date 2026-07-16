from pathlib import Path

from spotify_public_exporter.exporters.json_exporter import write_json
from spotify_public_exporter.extractor import PaginationState, _build_export
from spotify_public_exporter.input import parse_playlist_reference


def test_json_output_schema_and_no_credential_fields(tmp_path: Path) -> None:
    reference = parse_playlist_reference("spotify:playlist:4ANVDtJVtVMVc2Nk79VU1M")
    node = {"name": "Fixture", "revisionId": "rev", "content": {}, "images": {"items": []}}
    result = _build_export(reference, node, PaginationState(expected_count=0, observed_revisions={"rev"}), "ZZ")
    path = write_json(result, tmp_path / "export.json")
    text = path.read_text(encoding="utf-8")
    assert '"user_login_used": false' in text
    assert '"spotify_oauth_used": false' in text
    assert '"anonymous_session_credentials_used": true' in text
    assert '"authorization"' not in text.lower()
    assert '"client-token"' not in text.lower()
    assert '"cookie"' not in text.lower()
    assert "persistedQuery" not in text

