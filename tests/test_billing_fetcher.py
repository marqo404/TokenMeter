"""Tests for src.meters.billing_fetcher.BillingFetcherMeter."""

from __future__ import annotations

from datetime import timedelta

from src.meters import BillingFetcherMeter
from src.models import MeterContext, MeterStatus, ProviderUsage


def _ctx(fixed_now, raw):
    ctx = MeterContext(
        window_start=fixed_now - timedelta(days=3),
        window_end=fixed_now,
    )
    ctx.raw_usage = list(raw)
    return ctx


def test_run_preserves_unique_invoices(fixed_now, sample_usage):
    ctx = _ctx(fixed_now, sample_usage)
    m = BillingFetcherMeter()
    result = m.run(ctx)
    assert result.status == MeterStatus.SUCCESS
    assert len(ctx.invoices) == len(sample_usage)


def test_run_dedupes_duplicates(fixed_now, sample_usage):
    raw = list(sample_usage) + list(sample_usage)  # duplicate every record
    ctx = _ctx(fixed_now, raw)
    m = BillingFetcherMeter()
    m.run(ctx)
    assert len(ctx.invoices) == len(sample_usage)


def test_run_keeps_higher_cost_copy(fixed_now):
    a = ProviderUsage(
        provider="mimo",
        model="mimo-v2.5-pro",
        tokens_in=10,
        tokens_out=5,
        cost_usd=10.0,
        timestamp=fixed_now,
        invoice_id="dup-1",
    )
    b = ProviderUsage(
        provider="mimo",
        model="mimo-v2.5-pro",
        tokens_in=10,
        tokens_out=5,
        cost_usd=99.0,  # higher cost — should win
        timestamp=fixed_now,
        invoice_id="dup-1",
    )
    ctx = _ctx(fixed_now, [a, b])
    m = BillingFetcherMeter()
    m.run(ctx)
    assert len(ctx.invoices) == 1
    assert ctx.invoices[0].cost_usd == 99.0


def test_dedupe_key_returns_string(fixed_now, sample_usage):
    key = BillingFetcherMeter._dedupe_key(sample_usage[0])
    assert isinstance(key, str)
    assert sample_usage[0].invoice_id in key


def test_stats_helper_reports_counts(fixed_now, sample_usage):
    ctx = _ctx(fixed_now, sample_usage)
    m = BillingFetcherMeter()
    m.run(ctx)
    s = m.stats(ctx)
    assert s["raw"] == len(sample_usage)
    assert s["invoices"] == len(ctx.invoices)


def test_rate_limited_provider_dropped(fixed_now, sample_usage):
    ctx = _ctx(fixed_now, sample_usage)
    m = BillingFetcherMeter(config={"rate_limited": ["openai"]})
    m.run(ctx)
    assert all(u.provider != "openai" for u in ctx.invoices)
