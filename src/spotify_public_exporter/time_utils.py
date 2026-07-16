"""UTC timestamp and duration helpers."""

from __future__ import annotations

from datetime import datetime, timezone


def parse_utc_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(timezone.utc)


def human_utc(value: str | None) -> str | None:
    parsed = parse_utc_iso(value)
    return parsed.strftime("%Y-%m-%d %H:%M:%S UTC") if parsed else None


def now_utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def format_duration(milliseconds: int) -> str:
    seconds = milliseconds // 1000
    days, remainder = divmod(seconds, 86_400)
    hours, remainder = divmod(remainder, 3_600)
    minutes, secs = divmod(remainder, 60)
    clock = f"{hours:02d}:{minutes:02d}:{secs:02d}"
    if not days:
        return clock
    unit = "day" if days == 1 else "days"
    return f"{days} {unit}, {clock}"
