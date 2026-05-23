"""Tests for src.meters.normalizer.NormalizerMeter."""

from __future__ import annotations

from datetime import timedelta

from src.meters import NormalizerMeter
from src.models import BillingPoint, MeterContext, MeterStatus, ProviderUsage


def _ctx(fixed_now, raw):
    ctx = MeterContext(
        window_start=fixed_now - timedelta(days=3),
        window_end=fixed_now,
    )
    ctx.raw_usage = list(raw)
    ctx.invoices = list(raw)
    return ctx


def test_run_produces_billing_points(fixed_now, sample_usage):
    ctx = _ctx(fixed_now, sample_usage)
    m = NormalizerMeter()
    result = m.run(ctx)
    assert result.status == MeterStatus.SUCCESS
    assert ctx.normalized_points
    assert all(isinstance(p, BillingPoint) for p in ctx.normalized_points)


def test_billing_point_fields_populated(fixed_now, sample_usage):
    ctx = _ctx(fixed_now, sample_usage)
    NormalizerMeter().run(ctx)
    p = ctx.normalized_points[0]
    assert p.provider
    assert p.model
    assert p.tokens_in >= 0
    assert p.tokens_out >= 0
    assert p.cost_usd > 0
    assert p.timestamp is not None


def test_per_model_breakdown_keyed_by_provider_model(fixed_now, sample_usage):
    ctx = _ctx(fixed_now, sample_usage)
    m = NormalizerMeter()
    m.run(ctx)
    breakdown = m.per_model_breakdown(ctx)
    assert breakdown
    for key, stats in breakdown.items():
        assert "::" in key
        assert "provider" in stats and "model" in stats
        assert stats["cost_usd"] >= 0


def test_empty_raw_usage_yields_empty_points(fixed_now):
    ctx = _ctx(fixed_now, [])
    result = NormalizerMeter().run(ctx)
    assert ctx.normalized_points == []
    assert result.status == MeterStatus.DEGRADED  # nothing normalized


def test_preserves_provider_attribution(fixed_now, sample_usage):
    ctx = _ctx(fixed_now, sample_usage)
    NormalizerMeter().run(ctx)
    raw_providers = {u.provider for u in sample_usage}
    norm_providers = {p.provider for p in ctx.normalized_points}
    assert raw_providers == norm_providers


def test_zero_cost_records_dropped_by_default(fixed_now, sample_usage):
    raw = list(sample_usage) + [
        ProviderUsage(
            provider="mimo",
            model="mimo-flash",
            tokens_in=10,
            tokens_out=10,
            cost_usd=0.0,  # should be dropped
            timestamp=fixed_now,
            invoice_id="zero",
        )
    ]
    ctx = _ctx(fixed_now, raw)
    NormalizerMeter().run(ctx)
    assert all(p.cost_usd > 0 for p in ctx.normalized_points)


def test_normalized_points_sorted_by_timestamp(fixed_now, sample_usage):
    ctx = _ctx(fixed_now, sample_usage)
    NormalizerMeter().run(ctx)
    timestamps = [p.timestamp for p in ctx.normalized_points]
    assert timestamps == sorted(timestamps)
