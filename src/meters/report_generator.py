"""ReportGeneratorMeter — produces the final SpendReport artifact.

The generator is the only meter that reads from the entire context; every
other meter only touches its slice. The output is a SpendReport dataclass
which the MeterDirector returns directly to callers and which the three
reporters (markdown / json / console) know how to render.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from ..models import (
    BillingPoint,
    MeterContext,
    MeterResult,
    MeterStatus,
    SpendReport,
)
from .base import Meter, MeterMeta


class ReportGeneratorMeter(Meter):
    """Seventh meter — assembles the SpendReport."""

    name = "report_generator"

    def __init__(self, *, top_models: int = 8, config: Optional[dict] = None) -> None:
        super().__init__(config=config)
        self.top_models_n = int(top_models)

    @property
    def meta(self) -> MeterMeta:
        return MeterMeta(
            name=self.name,
            description="Assemble the final SpendReport with breakdowns and anomalies.",
            consumes=("ctx.*",),
            produces=("ctx.report",),
        )

    # ------------------------------------------------------------------
    def run(self, ctx: MeterContext) -> MeterResult:
        per_provider = self._normalize_aggregates(ctx)
        top_models = self._top_models(ctx.normalized_points)
        total_cost = sum(stats["cost_usd"] for stats in per_provider.values())
        total_tokens = sum(int(stats["tokens"]) for stats in per_provider.values())
        report = SpendReport(
            window_start=ctx.window_start,
            window_end=ctx.window_end,
            total_cost_usd=round(total_cost, 4),
            total_tokens=total_tokens,
            per_provider=per_provider,
            top_models=top_models,
            burn_rate_per_day=ctx.burn_rate_per_day,
            eom_projection_usd=ctx.eom_projection_usd,
            alerts=list(ctx.alerts),
            meter_results=list(ctx.meter_results),
            normalized_points=list(ctx.normalized_points),
            sparkline=ctx.sparkline,
            anomalies=list(ctx.anomalies),
        )
        ctx.report = report

        status = MeterStatus.SUCCESS if total_cost > 0 else MeterStatus.DEGRADED
        notes = (
            f"providers={len(per_provider)} top_models={len(top_models)} "
            f"alerts={len(report.alerts)} anomalies={len(report.anomalies)}"
        )
        return MeterResult(
            meter=self.name,
            status=status,
            duration_ms=0.0,
            items_in=len(ctx.normalized_points),
            items_out=len(per_provider),
            notes=notes,
        )

    # ------------------------------------------------------------------
    def _normalize_aggregates(self, ctx: MeterContext) -> Dict[str, Dict[str, float]]:
        if ctx.aggregates:
            return {
                provider: {
                    "cost_usd": round(float(stats.get("cost_usd", 0.0)), 4),
                    "tokens": int(stats.get("tokens", 0) or 0),
                    "records": int(stats.get("records", 0) or 0),
                }
                for provider, stats in ctx.aggregates.items()
            }
        # rebuild from points if BudgetTracker didn't run for some reason
        out: Dict[str, Dict[str, float]] = {}
        for p in ctx.normalized_points:
            bucket = out.setdefault(
                p.provider, {"cost_usd": 0.0, "tokens": 0, "records": 0}
            )
            bucket["cost_usd"] += p.cost_usd
            bucket["tokens"] += p.total_tokens()
            bucket["records"] += 1
        for stats in out.values():
            stats["cost_usd"] = round(stats["cost_usd"], 4)
        return out

    def _top_models(self, points: List[BillingPoint]) -> List[Dict[str, Any]]:
        if not points:
            return []
        agg: Dict[tuple, Dict[str, Any]] = {}
        for p in points:
            key = (p.provider, p.model)
            bucket = agg.setdefault(
                key,
                {"provider": p.provider, "model": p.model, "cost_usd": 0.0, "tokens": 0},
            )
            bucket["cost_usd"] += p.cost_usd
            bucket["tokens"] += p.total_tokens()
        ordered = sorted(agg.values(), key=lambda d: d["cost_usd"], reverse=True)
        for entry in ordered:
            entry["cost_usd"] = round(entry["cost_usd"], 4)
        return ordered[: self.top_models_n]
