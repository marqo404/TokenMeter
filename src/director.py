"""MeterDirector — sync orchestrator for the 7-meter pipeline.

Owns the SqliteDB and (optionally) the AlertSink set. Builds a fresh
MeterContext per `run_once`, walks the meters in fixed order, collects a
SpendReport, and returns it to the caller. The director is the single
entry point exercised by the CLI, the demo script, and Phase B tests.
"""

from __future__ import annotations

import time
from datetime import datetime
from typing import Any, Dict, List, Optional

from .alerts.sinks import AlertSink, build_sinks
from .meters import (
    AlertRouterMeter,
    BillingFetcherMeter,
    BudgetTrackerMeter,
    Meter,
    NormalizerMeter,
    ProviderClientMeter,
    ReportGeneratorMeter,
    TimeseriesStoreMeter,
)
from .models import Budget, MeterContext, SpendReport
from .providers import ProviderAdapter, build_default_adapters
from .storage import SqliteDB
from .utils.logger import get_logger
from .utils.timeparse import now_utc, parse_window


class MeterDirector:
    """Top-level facade that runs the seven meters end-to-end.

    Construction options:
      * `db_path`       — sqlite path (':memory:' for ephemeral runs)
      * `adapters`      — override the default adapter line-up (testing)
      * `budgets`       — pre-seeded Budget objects
      * `sinks`         — pre-built AlertSinks; falls back to console if None
      * `config`        — opaque dict surfaced into every Meter via .config
    """

    def __init__(
        self,
        *,
        db_path: str = ":memory:",
        adapters: Optional[List[ProviderAdapter]] = None,
        budgets: Optional[List[Budget]] = None,
        sinks: Optional[List[AlertSink]] = None,
        config: Optional[Dict[str, Any]] = None,
    ) -> None:
        self.config: Dict[str, Any] = dict(config or {})
        self._log = get_logger("tokenmeter.director")
        self.db = SqliteDB(db_path)
        self.adapters: List[ProviderAdapter] = adapters or build_default_adapters()
        self.budgets: List[Budget] = list(budgets or [])
        self.sinks: List[AlertSink] = (
            sinks if sinks is not None else build_sinks(self.config.get("alerts", {}))
        )
        self.meters: List[Meter] = self._build_meters()

    # ------------------------------------------------------------------
    def _build_meters(self) -> List[Meter]:
        return [
            ProviderClientMeter(adapters=self.adapters, config=self.config),
            BillingFetcherMeter(config=self.config.get("billing", {})),
            NormalizerMeter(config=self.config.get("normalizer", {})),
            BudgetTrackerMeter(budgets=self.budgets, config=self.config.get("budgets", {})),
            AlertRouterMeter(sinks=self.sinks, config=self.config.get("alerts", {})),
            TimeseriesStoreMeter(self.db, config=self.config.get("storage", {})),
            ReportGeneratorMeter(
                top_models=self.config.get("reports", {}).get("top_models", 8),
                config=self.config.get("reports", {}),
            ),
        ]

    # ------------------------------------------------------------------
    def __repr__(self) -> str:  # pragma: no cover - cosmetic
        return (
            f"<MeterDirector adapters={len(self.adapters)} "
            f"meters={len(self.meters)} db={self.db.db_path!r}>"
        )

    # ==================================================================
    # primary lifecycle entry points

    def run_once(
        self,
        *,
        window: str = "7d",
        ref: Optional[datetime] = None,
    ) -> SpendReport:
        """Execute the pipeline once and return a SpendReport."""

        start, end = parse_window(window, ref=ref)
        ctx = MeterContext(window_start=start, window_end=end, config=self.config)
        for meter in self.meters:
            result = meter.execute(ctx)
            ctx.add_result(result)
            # ReportGeneratorMeter snapshots ctx.meter_results into the report
            # before its own result is appended; patch the report so callers
            # always see all 7 meter receipts on the final artifact.
            if ctx.report is not None and result not in ctx.report.meter_results:
                ctx.report.meter_results.append(result)
        if ctx.report is None:
            # ReportGeneratorMeter always populates ctx.report on success;
            # if it didn't, build a degraded shell so the caller still gets
            # a SpendReport with the meter receipts attached.
            ctx.report = self._fallback_report(ctx)
        return ctx.report

    def sync_now(self, window: str = "1d") -> SpendReport:
        """Alias for run_once — semantic match for 'sync provider data now'."""

        return self.run_once(window=window)

    def tail(
        self,
        *,
        window: str = "1h",
        interval_seconds: int = 60,
        max_iterations: Optional[int] = None,
    ) -> List[SpendReport]:
        """Run the pipeline in a sync poll loop. Returns reports collected.

        `max_iterations=None` runs forever (CLI watch mode); tests pass an
        explicit count to keep the loop bounded.
        """

        reports: List[SpendReport] = []
        i = 0
        while max_iterations is None or i < max_iterations:
            report = self.run_once(window=window)
            reports.append(report)
            i += 1
            if max_iterations is not None and i >= max_iterations:
                break
            time.sleep(max(int(interval_seconds), 1))
        return reports

    # ==================================================================
    # diagnostics / introspection

    def stats(self) -> Dict[str, Any]:
        """Return a snapshot used by the CLI `stats` and demo banner."""

        return {
            "adapters": [a.name for a in self.adapters],
            "meters": [m.meta.name for m in self.meters],
            "db_path": self.db.db_path,
            "budgets": [
                {"provider": b.provider, "period": b.period.value} for b in self.budgets
            ],
            "sinks": [s.name for s in self.sinks],
        }

    def add_budget(self, budget: Budget) -> None:
        """Persist a budget to SQLite and the in-memory tracker."""

        self.budgets.append(budget)
        self.db.upsert_budget(budget)
        # rebuild meters so BudgetTrackerMeter sees the new budget
        self.meters = self._build_meters()

    def close(self) -> None:
        """Release the SQLite connection."""

        self.db.close()

    # ------------------------------------------------------------------
    def _fallback_report(self, ctx: MeterContext) -> SpendReport:
        return SpendReport(
            window_start=ctx.window_start,
            window_end=ctx.window_end,
            total_cost_usd=ctx.total_cost_usd(),
            total_tokens=ctx.total_tokens(),
            per_provider=ctx.aggregates,
            top_models=[],
            burn_rate_per_day=ctx.burn_rate_per_day,
            eom_projection_usd=ctx.eom_projection_usd,
            alerts=list(ctx.alerts),
            meter_results=list(ctx.meter_results),
            normalized_points=list(ctx.normalized_points),
            sparkline=ctx.sparkline,
            anomalies=list(ctx.anomalies),
        )

    # ------------------------------------------------------------------
    # context manager support

    def __enter__(self) -> "MeterDirector":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()
