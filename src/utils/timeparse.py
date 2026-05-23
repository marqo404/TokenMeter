"""Parse human time-window strings into (start, end) datetime tuples."""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Tuple

_RELATIVE = re.compile(r"^(\d+)\s*([smhdw])$", re.IGNORECASE)

_UNIT_SECONDS = {
    "s": 1,
    "m": 60,
    "h": 3600,
    "d": 86400,
    "w": 604800,
}


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def parse_window(spec: str, *, ref: datetime | None = None) -> Tuple[datetime, datetime]:
    """Parse '7d', '24h', 'today', 'yesterday', 'mtd' into a window.

    Returns (start, end) both timezone-aware UTC.
    """

    if not spec:
        raise ValueError("window spec must be non-empty")
    base = ref or now_utc()
    s = spec.strip().lower()

    if s in {"today"}:
        start = base.replace(hour=0, minute=0, second=0, microsecond=0)
        return start, base
    if s in {"yesterday"}:
        start = (base - timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        end = start + timedelta(days=1)
        return start, end
    if s in {"mtd", "month"}:
        start = base.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        return start, base
    if s in {"ytd", "year"}:
        start = base.replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0)
        return start, base

    m = _RELATIVE.match(s)
    if not m:
        raise ValueError(f"unrecognised window spec: {spec!r}")
    n = int(m.group(1))
    unit = m.group(2).lower()
    seconds = n * _UNIT_SECONDS[unit]
    return base - timedelta(seconds=seconds), base


def humanize(window: Tuple[datetime, datetime]) -> str:
    s, e = window
    secs = (e - s).total_seconds()
    if secs >= 86400:
        return f"{secs / 86400:.1f}d"
    if secs >= 3600:
        return f"{secs / 3600:.1f}h"
    return f"{secs:.0f}s"


def daily_buckets(window: Tuple[datetime, datetime]) -> int:
    s, e = window
    return max(1, int((e - s).total_seconds() // 86400) + 1)
