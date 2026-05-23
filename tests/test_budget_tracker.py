"""Tests for src.meters.budget_tracker.BudgetTrackerMeter."""

from __future__ import annotations

from datetime import timedelta

from src.meters import BudgetTrackerMeter
from src.models import (
    BillingPoint,
    Budget,
    BudgetPeriod,
    MeterContext,
    MeterStatus,
)


def _ctx(fixed_now, points):
    ctx = MeterContext(
        window_start=fixed_now - timedelta(days=7),
        window_end=fixed_now,
    )
    ctx.normalized_points = list(points)
    return ctx


def test_run_populates_aggregates(fixed_now, sample_points):
    ctx = _ctx(fixed_now, sample_points)
    m = BudgetTrackerMeter()
    result = m.run(ctx)
    assert result.status == MeterStatus.SUCCESS
    assert "mimo" in ctx.aggregates
    assert ctx.aggregates["mimo"]["cost_usd"] > 0


def test_run_sets_burn_rate_and_eom(fixed_now, sample_points):
    ctx = _ctx(fixed_now, sample_points)
    BudgetTrackerMeter().run(ctx)
    assert ctx.burn_rate_per_day >= 0
    assert ctx.eom_projection_usd >= 0


def test_default_budgets_returned_when_none_supplied():
    m = BudgetTrackerMeter()
    defaults = m._default_budgets()
    providers = {b.provider for b in defaults}
    assert {"mimo", "openai", "anthropic", "global"} <= providers
    assert all(b.hard_cap_usd is not None for b in defaults)


def test_run_uses_default_budgets_when_ctx_empty(fixed_now, sample_points):
    ctx = _ctx(fixed_now, sample_points)
    BudgetTrackerMeter().run(ctx)
    # ctx.budgets gets populated via defaults
    assert len(ctx.budgets) >= 5


def test_hard_cap_breach_appends_alerts(fixed_now):
    # build a single point with cost that exceeds a tiny hard cap
    big = BillingPoint(
        provider="mimo",
        model="mimo-flash",
        tokens_in=10,
        tokens_out=10,
        cost_usd=500.0,
        timestamp=fixed_now,
        invoice_id="big",
    )
    ctx = _ctx(fixed_now, [big])
    tight_budget = Budget(
        provider="mimo",
        period=BudgetPeriod.MONTHLY,
        hard_cap_usd=100.0,
    )
    m = BudgetTrackerMeter(budgets=[tight_budget])
    m.run(ctx)
    assert any(a.provider == "mimo" for a in ctx.alerts)


def test_no_points_yields_degraded(fixed_now):
    ctx = _ctx(fixed_now, [])
    result = BudgetTrackerMeter().run(ctx)
    assert result.status == MeterStatus.DEGRADED
