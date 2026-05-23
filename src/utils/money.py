"""USD money helpers — formatting, sums, deltas, percent math."""

from __future__ import annotations

from typing import Iterable


def format_usd(amount: float, *, precision: int = 2, sign: bool = False) -> str:
    """Render a float as a USD-prefixed string with thousands separator."""

    if amount is None:
        return "$0.00"
    prefix = ""
    if sign and amount > 0:
        prefix = "+"
    if amount < 0:
        prefix = "-"
        amount = -amount
    return f"{prefix}${amount:,.{precision}f}"


def sum_usd(values: Iterable[float]) -> float:
    """Stable sum that ignores None entries."""

    total = 0.0
    for v in values:
        if v is None:
            continue
        total += float(v)
    return round(total, 6)


def diff_usd(a: float, b: float) -> float:
    """Return a - b, rounded to cents."""

    return round(float(a) - float(b), 6)


def percent(numerator: float, denominator: float) -> float:
    """Safe percent helper. Returns 0.0 on zero denominator."""

    if not denominator:
        return 0.0
    return round((float(numerator) / float(denominator)) * 100.0, 4)


def delta_pct(current: float, baseline: float) -> float:
    """Percent change between baseline and current. 0 baseline -> 0."""

    if not baseline:
        return 0.0
    return round(((current - baseline) / baseline) * 100.0, 2)


def short_money(amount: float) -> str:
    """Compact $ formatter — $1.2K, $14.7M."""

    a = float(amount or 0.0)
    sign = "-" if a < 0 else ""
    a = abs(a)
    if a >= 1_000_000:
        return f"{sign}${a/1_000_000:.2f}M"
    if a >= 1_000:
        return f"{sign}${a/1_000:.2f}K"
    return f"{sign}${a:.2f}"
