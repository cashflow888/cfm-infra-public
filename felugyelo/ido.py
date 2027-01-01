"""UTC ISO-8601 timestamp helpers. Accepts Z and numeric offsets."""

from __future__ import annotations

from datetime import datetime, timezone


def parse_z(ts):
    """Parse an ISO-8601 timestamp and return an aware UTC datetime.

    Empty or invalid values return None. A trailing Z (including ZZ) is treated
    as UTC. Naive timestamps are interpreted as UTC. Offset timestamps are
    converted to UTC.
    """
    if not ts:
        return None
    raw = str(ts).strip()
    if not raw:
        return None
    if raw.endswith("Z"):
        raw = raw.rstrip("Z") + "+00:00"
    if raw.endswith("+00:00+00:00"):
        raw = raw[: -len("+00:00")]
    try:
        dt = datetime.fromisoformat(raw)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def utc_now_iso():
    """Return the current UTC time as ISO-8601 with a Z suffix."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
