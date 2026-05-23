"""TimeseriesStoreMeter — persists BillingPoints to SQLite under a Lock.

The SqliteDB itself owns the threading.RLock; this meter re-uses that DB
instance and emits rolling-window aggregates back into the context. The
store is the only stateful component in the pipeline — every other meter
is pure(-ish).
"""

from __future__ import annotations

from typing import Dict, Optional

from ..models import MeterContext, MeterResult, MeterStatus
from ..storage import SqliteDB
from ..utils.sparkline import sparkline
from .base import Meter, MeterMeta


class TimeseriesStoreMeter(Meter):
    """Sixth meter — writes points and returns rolling aggregates."""

    name = "timeseries_store"

    def __init__(self, db: SqliteDB, *, config: Optional[dict] = None) -> None:
        super().__init__(config=config)
        self.db = db

    @property
    def meta(self) -> MeterMeta:
        return MeterMeta(
            name=self.name,
            description="Persist BillingPoints and emit rolling-window aggregates.",
            consumes=("ctx.normalized_points",),
            produces=("ctx.aggregates", "ctx.sparkline"),
        )

    # ------------------------------------------------------------------
    def run(self, ctx: MeterContext) -> MeterResult:
        inserted = self.db.write_points(ctx.normalized_points)
        agg = self.db.aggregate_by_provider(ctx.window_start, ctx.window_end)
        if agg:
            # the BudgetTracker already populated aggregates from in-memory points;
            # prefer DB-backed numbers if the DB is non-empty (covers the live case
            # where TimeseriesStoreMeter pulls in older points).
            ctx.aggregates = self._merge_aggregates(ctx.aggregates, agg)

        # daily sparkline across all providers — pull straight from points so
        # the value is correct on first run before the DB is warm.
        ctx.sparkline = self._daily_sparkline(ctx)

        status = MeterStatus.SUCCESS
        if not ctx.normalized_points:
            status = MeterStatus.DEGRADED
        notes = f"inserted={inserted} db_providers={len(agg)}"
        return MeterResult(
            meter=self.name,
            status=status,
            duration_ms=0.0,
            items_in=len(ctx.normalized_points),
            items_out=inserted,
            notes=notes,
        )

    # ------------------------------------------------------------------
    @staticmethod
    def _merge_aggregates(
        in_memory: Dict[str, Dict[str, float]],
        db_agg: Dict[str, Dict[str, float]],
    ) -> Dict[str, Dict[str, float]]:
        out: Dict[str, Dict[str, float]] = {}
        keys = set(in_memory) | set(db_agg)
        for k in keys:
            mem = in_memory.get(k, {})
            db = db_agg.get(k, {})
            out[k] = {
                "cost_usd": float(db.get("cost_usd") or mem.get("cost_usd") or 0.0),
                "tokens": int(db.get("tokens") or mem.get("tokens") or 0),
                "records": int(db.get("records") or mem.get("records") or 0),
            }
        return out

    @staticmethod
    def _daily_sparkline(ctx: MeterContext) -> str:
        if not ctx.normalized_points:
            return ""
        per_day: Dict[str, float] = {}
        for p in ctx.normalized_points:
            day = p.timestamp.date().isoformat()
            per_day[day] = per_day.get(day, 0.0) + p.cost_usd
        ordered = [v for _, v in sorted(per_day.items())]
        return sparkline(ordered)
