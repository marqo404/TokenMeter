"""Domain schemas for TokenMeter."""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional


class MeterStatus(Enum):
    """Result status emitted by every Meter."""

    SUCCESS = "success"
    SKIPPED = "skipped"
    DEGRADED = "degraded"
    FAILED = "failed"


class AlertSeverity(Enum):
    """Severity grading used by AlertRouterMeter."""

    INFO = "info"
    WARN = "warn"
    HIGH = "high"
    CRITICAL = "critical"


class BudgetPeriod(Enum):
    """Budget evaluation window."""

    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"


@dataclass
class ProviderUsage:
    """Raw usage snapshot returned by a ProviderAdapter for a single window."""

    provider: str
    model: str
    tokens_in: int
    tokens_out: int
    cost_usd: float
    timestamp: datetime
    invoice_id: str
    # MiMo-specific extras (optional for other providers)
    reasoning_tokens: int = 0
    batch_discount: float = 0.0
    agent_session_id: Optional[str] = None
    raw: Dict[str, Any] = field(default_factory=dict)

    def total_tokens(self) -> int:
        return self.tokens_in + self.tokens_out + self.reasoning_tokens


@dataclass
class BillingPoint:
    """Normalized billing record persisted to the timeseries store."""

    provider: str
    model: str
    tokens_in: int
    tokens_out: int
    cost_usd: float
    timestamp: datetime
    invoice_id: str
    reasoning_tokens: int = 0
    agent_session_id: Optional[str] = None

    def to_row(self) -> tuple:
        return (
            self.provider,
            self.model,
            int(self.tokens_in),
            int(self.tokens_out),
            float(self.cost_usd),
            self.timestamp.isoformat(),
            self.invoice_id,
            int(self.reasoning_tokens),
            self.agent_session_id or "",
        )

    def total_tokens(self) -> int:
        return self.tokens_in + self.tokens_out + self.reasoning_tokens


@dataclass
class Budget:
    """Configured spending limit for a provider (or 'global')."""

    provider: str
    period: BudgetPeriod
    hard_cap_usd: Optional[float] = None
    daily_cap_usd: Optional[float] = None
    percent_of_total: Optional[float] = None
    label: str = ""

    def is_global(self) -> bool:
        return self.provider == "global"


@dataclass
class Alert:
    """Alert fired by AlertRouterMeter when a rule trips."""

    rule: str
    provider: str
    severity: AlertSeverity
    message: str
    triggered_at: datetime
    current_value: float
    threshold: float
    extra: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["severity"] = self.severity.value
        d["triggered_at"] = self.triggered_at.isoformat()
        return d


@dataclass
class MeterResult:
    """Per-meter execution receipt aggregated by the MeterDirector."""

    meter: str
    status: MeterStatus
    duration_ms: float
    items_in: int = 0
    items_out: int = 0
    notes: str = ""
    error: Optional[str] = None


@dataclass
class SpendReport:
    """Final artifact returned by MeterDirector.run_once."""

    window_start: datetime
    window_end: datetime
    total_cost_usd: float
    total_tokens: int
    per_provider: Dict[str, Dict[str, float]]
    top_models: List[Dict[str, Any]]
    burn_rate_per_day: float
    eom_projection_usd: float
    alerts: List[Alert]
    meter_results: List[MeterResult]
    normalized_points: List[BillingPoint] = field(default_factory=list)
    sparkline: str = ""
    anomalies: List[Dict[str, Any]] = field(default_factory=list)
    generated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def successful(self) -> bool:
        return all(r.status == MeterStatus.SUCCESS for r in self.meter_results)
