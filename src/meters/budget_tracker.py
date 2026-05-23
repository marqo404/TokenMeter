"""BudgetTrackerMeter — evaluates spend vs budgets, projects EOM.

Reads BillingPoints from the context, applies budget rules, and writes:

  * ctx.aggregates       — per-provider cost/tokens
  * ctx.burn_rate_per_day
  * ctx.eom_projection_usd
  * ctx.alerts (extended) — only spend-vs-budget alerts here

The AlertRouterMeter routes whatever the BudgetTracker filed, plus its own
anomaly detector pass.
"""

from __future__ import annotations

from datetime import datetime
from typing import Dict, List, Optional

from ..budgets import BudgetRule, evaluate_rules, project_per_provider
from ..budgets.forecaster import burn_rate
from ..models import Budget, BudgetPeriod, MeterContext, MeterResult, MeterStatus
from .base import Meter, MeterMeta


class BudgetTrackerMeter(Meter):
    """Fourth meter — runs budget rule evaluation."""

    name = "budget_tracker"

    def __init__(
        self,
        *,
        budgets: Optional[List[Budget]] = None,
        config: Optional[dict] = None,
    ) -> None:
        super().__init__(config=config)
        self.budgets: List[Budget] = list(budgets or [])

    @property
    def meta(self) -> MeterMeta:
        return MeterMeta(
            name=self.name,
            description="Evaluate spend against per-provider and global budgets.",
            consumes=("ctx.normalized_points", "ctx.budgets"),
            produces=(
                "ctx.aggregates",
                "ctx.alerts",
                "ctx.burn_rate_per_day",
                "ctx.eom_projection_usd",
            ),
        )

    # ------------------------------------------------------------------
    def run(self, ctx: MeterContext) -> MeterResult:
        budgets: List[Budget] = list(ctx.budgets) + list(self.budgets)
        if not budgets:
            budgets = self._default_budgets()
        ctx.budgets = budgets

        # build aggregates
        aggregates: Dict[str, Dict[str, float]] = {}
        for p in ctx.normalized_points:
            bucket = aggregates.setdefault(
                p.provider,
                {"cost_usd": 0.0, "tokens": 0, "records": 0},
            )
            bucket["cost_usd"] += p.cost_usd
            bucket["tokens"] += p.total_tokens()
            bucket["records"] += 1
        ctx.aggregates = aggregates

        # forecast
        window_days = max(ctx.window_days(), 1.0)
        ctx.burn_rate_per_day = burn_rate(ctx.normalized_points, window_days)
        eom_per_provider = project_per_provider(
            ctx.normalized_points, when=datetime.utcnow()
        )
        ctx.eom_projection_usd = round(sum(eom_per_provider.values()), 4)

        # rule evaluation
        rules: List[BudgetRule] = []
        for b in budgets:
            rules.extend(BudgetRule.from_budget(b))
        new_alerts = evaluate_rules(
            rules,
            ctx.normalized_points,
            window_days=window_days,
            eom_projection=eom_per_provider,
            now=datetime.utcnow(),
        )
        ctx.alerts.extend(new_alerts)

        status = MeterStatus.SUCCESS
        if not ctx.normalized_points:
            status = MeterStatus.DEGRADED
        notes = (
            f"rules={len(rules)} alerts_added={len(new_alerts)} "
            f"providers={len(aggregates)}"
        )
        return MeterResult(
            meter=self.name,
            status=status,
            duration_ms=0.0,
            items_in=len(ctx.normalized_points),
            items_out=len(new_alerts),
            notes=notes,
        )

    # ------------------------------------------------------------------
    def _default_budgets(self) -> List[Budget]:
        """Sensible cross-provider defaults if the user supplied none."""

        return [
            Budget(
                provider="mimo",
                period=BudgetPeriod.MONTHLY,
                hard_cap_usd=2000.0,
                daily_cap_usd=120.0,
                label="MiMo flagship",
            ),
            Budget(
                provider="anthropic",
                period=BudgetPeriod.MONTHLY,
                hard_cap_usd=1500.0,
                label="Claude",
            ),
            Budget(
                provider="openai",
                period=BudgetPeriod.MONTHLY,
                hard_cap_usd=1200.0,
                label="GPT",
            ),
            Budget(
                provider="xai",
                period=BudgetPeriod.MONTHLY,
                hard_cap_usd=400.0,
                label="Grok",
            ),
            Budget(
                provider="google",
                period=BudgetPeriod.MONTHLY,
                hard_cap_usd=400.0,
                label="Gemini",
            ),
            Budget(
                provider="global",
                period=BudgetPeriod.MONTHLY,
                hard_cap_usd=5000.0,
                label="All providers",
            ),
        ]
