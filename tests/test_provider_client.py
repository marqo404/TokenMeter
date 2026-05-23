"""Tests for src.meters.provider_client.ProviderClientMeter."""

from __future__ import annotations

from datetime import timedelta

from src.meters import ProviderClientMeter
from src.models import MeterContext, MeterStatus


def _ctx(fixed_now) -> MeterContext:
    return MeterContext(
        window_start=fixed_now - timedelta(days=3),
        window_end=fixed_now,
    )


def test_default_adapters_when_none_passed():
    m = ProviderClientMeter()
    assert len(m.adapters) == 5
    assert m.adapters[0].name == "mimo"


def test_run_populates_raw_usage(fixed_now):
    m = ProviderClientMeter()
    ctx = _ctx(fixed_now)
    result = m.run(ctx)
    assert result.status == MeterStatus.SUCCESS
    assert len(ctx.raw_usage) > 0
    assert result.items_out == len(ctx.raw_usage)


def test_adapter_summary_returns_five_provider_keys():
    summary = ProviderClientMeter().adapter_summary()
    assert set(summary.keys()) == {"mimo", "openai", "anthropic", "xai", "google"}
    assert "models" in summary["mimo"]
    assert "class" in summary["mimo"]


def test_mimo_records_have_agent_session_id(fixed_now):
    m = ProviderClientMeter()
    ctx = _ctx(fixed_now)
    m.run(ctx)
    mimo = [u for u in ctx.raw_usage if u.provider == "mimo"]
    assert mimo
    assert all(u.agent_session_id for u in mimo)


def test_non_mimo_records_have_no_agent_session_id(fixed_now):
    m = ProviderClientMeter()
    ctx = _ctx(fixed_now)
    m.run(ctx)
    others = [u for u in ctx.raw_usage if u.provider != "mimo"]
    assert others
    assert all(not u.agent_session_id for u in others)


def test_execute_returns_success_result(fixed_now):
    m = ProviderClientMeter()
    ctx = _ctx(fixed_now)
    result = m.execute(ctx)
    assert result.status == MeterStatus.SUCCESS
    assert result.duration_ms > 0
    assert result.meter == "provider_client"
