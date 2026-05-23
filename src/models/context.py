"""MeterContext flowing across the 7-meter pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional

from .schemas import (
    Alert,
    BillingPoint,
    Budget,
    MeterResult,
    ProviderUsage,
    SpendReport,
)


@dataclass
class MeterContext:
    """Mutable bag passed through every Meter in sequence.

    Each meter populates one or two fields; downstream meters consume them.
    The MeterDirector owns the lifecycle and finalizes the SpendReport.
    """

    window_start: datetime
    window_end: datetime
    raw_usage: List[ProviderUsage] = field(default_factory=list)
    invoices: List[ProviderUsage] = field(default_factory=list)
    normalized_points: List[BillingPoint] = field(default_factory=list)
    budgets: List[Budget] = field(default_factory=list)
    alerts: List[Alert] = field(default_factory=list)
    meter_results: List[MeterResult] = field(default_factory=list)
    aggregates: Dict[str, Dict[str, float]] = field(default_factory=dict)
    burn_rate_per_day: float = 0.0
    eom_projection_usd: float = 0.0
    sparkline: str = ""
    anomalies: List[Dict[str, Any]] = field(default_factory=list)
    report: Optional[SpendReport] = None
    config: Dict[str, Any] = field(default_factory=dict)

    def window_days(self) -> float:
        delta = self.window_end - self.window_start
        return max(delta.total_seconds() / 86400.0, 1e-6)

    def total_cost_usd(self) -> float:
        return sum(p.cost_usd for p in self.normalized_points)

    def total_tokens(self) -> int:
        return sum(p.total_tokens() for p in self.normalized_points)

    def providers(self) -> List[str]:
        return sorted({p.provider for p in self.normalized_points})

    def add_result(self, result: MeterResult) -> None:
        self.meter_results.append(result)
