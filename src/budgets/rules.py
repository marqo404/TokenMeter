"""Budget rules + evaluator."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Dict, List, Optional

from ..models import Alert, AlertSeverity, BillingPoint, Budget, BudgetPeriod
from ..utils.money import percent


@dataclass
class BudgetRule:
    """Concrete rule produced from a Budget config entry.

    Each Budget can express up to four rule kinds:
      * hard_cap        — fail-closed ceiling
      * daily_cap       — average daily ceiling
      * percent_of_total — share-of-fleet upper bound
      * project_eom     — month-end projection vs hard_cap
    """

    name: str
    provider: str
    kind: str
    threshold: float
    period: BudgetPeriod
    label: str = ""

    @classmethod
    def from_budget(cls, budget: Budget) -> List["BudgetRule"]:
        rules: List[BudgetRule] = []
        if budget.hard_cap_usd is not None:
            rules.append(
                cls(
                    name=f"{budget.provider}.hard_cap",
                    provider=budget.provider,
                    kind="hard_cap",
                    threshold=float(budget.hard_cap_usd),
                    period=budget.period,
                    label=budget.label,
                )
            )
            rules.append(
                cls(
                    name=f"{budget.provider}.eom_projection",
                    provider=budget.provider,
                    kind="project_eom",
                    threshold=float(budget.hard_cap_usd),
                    period=budget.period,
                    label=budget.label,
                )
            )
        if budget.daily_cap_usd is not None:
            rules.append(
                cls(
                    name=f"{budget.provider}.daily_cap",
                    provider=budget.provider,
                    kind="daily_cap",
                    threshold=float(budget.daily_cap_usd),
                    period=budget.period,
                    label=budget.label,
                )
            )
        if budget.percent_of_total is not None:
            rules.append(
                cls(
                    name=f"{budget.provider}.percent_of_total",
                    provider=budget.provider,
                    kind="percent_of_total",
                    threshold=float(budget.percent_of_total),
                    period=budget.period,
                    label=budget.label,
                )
            )
        return rules


def _severity_for(ratio: float) -> AlertSeverity:
    if ratio >= 1.25:
        return AlertSeverity.CRITICAL
    if ratio >= 1.0:
        return AlertSeverity.HIGH
    if ratio >= 0.85:
        return AlertSeverity.WARN
    return AlertSeverity.INFO


def evaluate_rules(
    rules: List[BudgetRule],
    points: List[BillingPoint],
    *,
    window_days: float,
    eom_projection: Dict[str, float],
    now: Optional[datetime] = None,
) -> List[Alert]:
    """Run every rule against the normalized points and return Alerts.

    Only rules that breach the WARN threshold (>= 0.85 of cap) emit alerts;
    the rest are silently OK. Per-provider totals are computed once.
    """

    now = now or datetime.utcnow()
    by_provider: Dict[str, float] = {}
    grand_total = 0.0
    for p in points:
        by_provider[p.provider] = by_provider.get(p.provider, 0.0) + p.cost_usd
        grand_total += p.cost_usd

    alerts: List[Alert] = []
    for rule in rules:
        spend = grand_total if rule.provider == "global" else by_provider.get(rule.provider, 0.0)
        if rule.kind == "hard_cap":
            current = spend
            ratio = current / rule.threshold if rule.threshold else 0.0
        elif rule.kind == "daily_cap":
            current = spend / max(window_days, 1e-6)
            ratio = current / rule.threshold if rule.threshold else 0.0
        elif rule.kind == "percent_of_total":
            current = percent(spend, grand_total)
            ratio = current / rule.threshold if rule.threshold else 0.0
        elif rule.kind == "project_eom":
            current = eom_projection.get(rule.provider, 0.0)
            ratio = current / rule.threshold if rule.threshold else 0.0
        else:
            continue
        if ratio < 0.85:
            continue
        severity = _severity_for(ratio)
        msg = (
            f"{rule.provider} {rule.kind} at {ratio*100:.1f}% of cap "
            f"(current={current:.2f}, threshold={rule.threshold:.2f})"
        )
        alerts.append(
            Alert(
                rule=rule.name,
                provider=rule.provider,
                severity=severity,
                message=msg,
                triggered_at=now,
                current_value=float(current),
                threshold=float(rule.threshold),
                extra={"kind": rule.kind, "ratio": round(ratio, 4)},
            )
        )
    return alerts
