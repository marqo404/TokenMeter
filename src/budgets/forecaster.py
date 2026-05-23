"""End-of-month projection helpers — linear and EWMA."""

from __future__ import annotations

import calendar
from datetime import datetime
from typing import Dict, List

from ..models import BillingPoint


def days_in_month(when: datetime) -> int:
    return calendar.monthrange(when.year, when.month)[1]


def linear_eom(spend_to_date: float, day_of_month: int, days_total: int) -> float:
    """Naive linear extrapolation: project current burn to month end."""

    if day_of_month <= 0:
        return 0.0
    rate = spend_to_date / day_of_month
    return round(rate * days_total, 4)


def ewma_eom(daily_spend: List[float], days_total: int, alpha: float = 0.4) -> float:
    """Exponentially-weighted moving average projection.

    Recent days are weighted more heavily than the start of the window.
    """

    if not daily_spend:
        return 0.0
    smoothed = daily_spend[0]
    for v in daily_spend[1:]:
        smoothed = alpha * v + (1 - alpha) * smoothed
    return round(smoothed * days_total, 4)


def project_per_provider(
    points: List[BillingPoint], *, when: datetime
) -> Dict[str, float]:
    """Project EOM spend per provider using a blend of linear + EWMA."""

    by_provider_day: Dict[str, Dict[str, float]] = {}
    for p in points:
        day_key = p.timestamp.date().isoformat()
        bucket = by_provider_day.setdefault(p.provider, {})
        bucket[day_key] = bucket.get(day_key, 0.0) + p.cost_usd

    total_days = days_in_month(when)
    day_of_month = max(when.day, 1)
    out: Dict[str, float] = {}
    for provider, day_map in by_provider_day.items():
        sorted_days = sorted(day_map.items())
        spend_total = sum(v for _, v in sorted_days)
        linear = linear_eom(spend_total, day_of_month, total_days)
        ewma = ewma_eom([v for _, v in sorted_days], total_days)
        # blend 60% linear / 40% ewma — linear anchors absolute level
        out[provider] = round(linear * 0.6 + ewma * 0.4, 4)
    return out


def burn_rate(points: List[BillingPoint], window_days: float) -> float:
    """Return USD/day burn rate across all providers."""

    if window_days <= 0:
        return 0.0
    return round(sum(p.cost_usd for p in points) / window_days, 4)
