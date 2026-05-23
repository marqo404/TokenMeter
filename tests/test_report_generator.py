"""Tests for src.meters.report_generator.ReportGeneratorMeter."""

from __future__ import annotations

from datetime import timedelta

from src.meters import ReportGeneratorMeter
from src.models import MeterContext, MeterStatus, SpendReport


def _ctx_with_aggregates(fixed_now, sample_points):
    ctx = MeterContext(
        window_start=fixed_now - timedelta(days=7),
        window_end=fixed_now,
    )
    ctx.normalized_points = list(sample_points)
    # mimic BudgetTracker output
    aggregates = {}
    for p in sample_points:
        bucket = aggregates.setdefault(
            p.provider, {"cost_usd": 0.0, "tokens": 0, "records": 0}
        )
        bucket["cost_usd"] += p.cost_usd
        bucket["tokens"] += p.total_tokens()
        bucket["records"] += 1
    ctx.aggregates = aggregates
    ctx.burn_rate_per_day = 12.5
    ctx.eom_projection_usd = 350.0
    ctx.sparkline = "▁▂▃▅▆█"
    return ctx


def test_run_produces_spend_report(fixed_now, sample_points):
    ctx = _ctx_with_aggregates(fixed_now, sample_points)
    m = ReportGeneratorMeter()
    result = m.run(ctx)
    assert result.status == MeterStatus.SUCCESS
    assert isinstance(ctx.report, SpendReport)


def test_report_per_provider_keyed_by_name(fixed_now, sample_points):
    ctx = _ctx_with_aggregates(fixed_now, sample_points)
    ReportGeneratorMeter().run(ctx)
    assert "mimo" in ctx.report.per_provider
    assert "openai" in ctx.report.per_provider


def test_report_total_cost_matches_sum(fixed_now, sample_points):
    ctx = _ctx_with_aggregates(fixed_now, sample_points)
    ReportGeneratorMeter().run(ctx)
    expected = sum(p.cost_usd for p in sample_points)
    assert abs(ctx.report.total_cost_usd - expected) < 0.5  # rounding tolerance


def test_top_models_capped_at_setting(fixed_now, sample_points):
    ctx = _ctx_with_aggregates(fixed_now, sample_points)
    m = ReportGeneratorMeter(top_models=3)
    m.run(ctx)
    assert len(ctx.report.top_models) <= 3
    for entry in ctx.report.top_models:
        assert {"provider", "model", "cost_usd", "tokens"} <= set(entry.keys())


def test_top_models_sorted_descending_by_cost(fixed_now, sample_points):
    ctx = _ctx_with_aggregates(fixed_now, sample_points)
    ReportGeneratorMeter().run(ctx)
    costs = [m["cost_usd"] for m in ctx.report.top_models]
    assert costs == sorted(costs, reverse=True)


def test_normalize_aggregates_returns_dict_shape(fixed_now, sample_points):
    ctx = _ctx_with_aggregates(fixed_now, sample_points)
    out = ReportGeneratorMeter()._normalize_aggregates(ctx)
    for stats in out.values():
        assert {"cost_usd", "tokens", "records"} <= set(stats.keys())


def test_run_with_no_points_returns_degraded(fixed_now):
    ctx = MeterContext(
        window_start=fixed_now - timedelta(days=1),
        window_end=fixed_now,
    )
    result = ReportGeneratorMeter().run(ctx)
    assert result.status == MeterStatus.DEGRADED
    assert ctx.report is not None
