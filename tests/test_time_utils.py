from spotify_public_exporter.time_utils import format_duration, human_utc, parse_utc_iso


def test_duration_calculation_formatting() -> None:
    assert format_duration((4 * 3600 + 32 * 60 + 18) * 1000) == "04:32:18"
    assert format_duration((3 * 86400 + 2 * 3600 + 14 * 60 + 9) * 1000) == "3 days, 02:14:09"


def test_one_day_duration_uses_singular_day() -> None:
    assert format_duration((86400 + 19 * 3600 + 45 * 60 + 31) * 1000) == "1 day, 19:45:31"


def test_multiple_day_duration_uses_plural_days() -> None:
    assert format_duration((2 * 86400 + 1) * 1000) == "2 days, 00:00:01"


def test_utc_timestamp_handling() -> None:
    assert human_utc("2024-01-01T12:00:00+02:00") == "2024-01-01 10:00:00 UTC"
    assert parse_utc_iso("not-a-date") is None
    assert parse_utc_iso("2024-01-01T00:00:00") is None
