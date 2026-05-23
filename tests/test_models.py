"""Tests for src.models — schemas + context."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from src.models import (
    Alert,
    AlertSeverity,
    BillingPoint,
    Budget,
    BudgetPeriod,
    MeterContext,
    MeterResult,
    MeterStatus,
    ProviderUsage,
    SpendReport,
)


def test_meter_status_has_success_and_failed():
    assert MeterStatus.SUCCESS.value == "success"
    assert MeterStatus.FAILED.value == "failed"
    assert {m.name for m in MeterStatus} >= {"SUCCESS", "FAILED", "DEGRADED", "SKIPPED"}


def test_alert_severity_members():
    names = {m.name for m in AlertSeverity}
    assert names == {"INFO", "WARN", "HIGH", "CRITICAL"}


def test_budget_period_monthly_present():
    assert BudgetPeriod.MONTHLY.value == "monthly"
    assert BudgetPeriod.WEEKLY.value == "weekly"
    assert BudgetPeriod.DAILY.value == "daily"


def test_provider_usage_total_tokens_sums_all_three(fixed_now):
    u = ProviderUsage(
        provider="mimo",
        model="mimo-v2.5-pro",
        tokens_in=100,
        tokens_out=50,
        cost_usd=1.0,
        timestamp=fixed_now,
        invoice_id="x",
        reasoning_tokens=25,
    )
    assert u.total_tokens() == 175


def test_billing_point_total_tokens_and_to_row(fixed_now):
    p = BillingPoint(
        provider="mimo",
        model="mimo-flash",
        tokens_in=10,
        tokens_out=20,
        cost_usd=0.5,
        timestamp=fixed_now,
        invoice_id="abc",
        reasoning_tokens=5,
        agent_session_id="agent-x",
    )
    assert p.total_tokens() == 35
    row = p.to_row()
    assert isinstance(row, tuple)
    assert len(row) == 9
    assert row[0] == "mimo"
    assert row[2] == 10 and row[3] == 20
    assert row[8] == "agent-x"


def test_billing_point_to_row_without_session_uses_empty_string(fixed_now):
    p = BillingPoint(
        provider="openai",
        model="gpt-4o",
        tokens_in=5,
        tokens_out=5,
        cost_usd=0.1,
        timestamp=fixed_now,
        invoice_id="a",
    )
    assert p.to_row()[8] == ""


def test_budget_is_global_only_for_global_provider():
    b1 = Budget(provider="global", period=BudgetPeriod.MONTHLY, hard_cap_usd=100)
    b2 = Budget(provider="mimo", period=BudgetPeriod.MONTHLY, hard_cap_usd=100)
    assert b1.is_global() is True
    assert b2.is_global() is False


def test_alert_to_dict_serializes_severity_and_timestamp(fixed_now):
    a = Alert(
        rule="r",
        provider="mimo",
        severity=AlertSeverity.CRITICAL,
        message="m",
        triggered_at=fixed_now,
        current_value=1.0,
        threshold=2.0,
        extra={"kind": "hard_cap"},
    )
    d = a.to_dict()
    assert d["severity"] == "critical"
    assert d["triggered_at"] == fixed_now.isoformat()
    assert d["rule"] == "r"
    assert d["extra"] == {"kind": "hard_cap"}


def test_meter_context_window_days_total_cost_tokens_providers(sample_points, fixed_now):
    ctx = MeterContext(
        window_start=fixed_now - timedelta(days=7),
        window_end=fixed_now,
        normalized_points=list(sample_points),
    )
    assert abs(ctx.window_days() - 7.0) < 1e-6
    assert ctx.total_cost_usd() > 0
    assert ctx.total_tokens() > 0
    providers = ctx.providers()
    assert "mimo" in providers
    assert sorted(providers) == providers  # sorted output


def test_meter_context_add_result_appends():
    ctx = MeterContext(window_start=datetime.now(timezone.utc), window_end=datetime.now(timezone.utc))
    r = MeterResult(meter="x", status=MeterStatus.SUCCESS, duration_ms=1.0)
    ctx.add_result(r)
    assert ctx.meter_results == [r]


def test_meter_result_optional_fields_default():
    r = MeterResult(meter="x", status=MeterStatus.SUCCESS, duration_ms=1.0)
    assert r.items_in == 0 and r.items_out == 0
    assert r.error is None
    assert r.notes == ""


def test_spend_report_successful_helper(fixed_now):
    ok = MeterResult(meter="a", status=MeterStatus.SUCCESS, duration_ms=1.0)
    bad = MeterResult(meter="b", status=MeterStatus.FAILED, duration_ms=1.0)
    rep = SpendReport(
        window_start=fixed_now,
        window_end=fixed_now,
        total_cost_usd=1.0,
        total_tokens=1,
        per_provider={},
        top_models=[],
        burn_rate_per_day=0.0,
        eom_projection_usd=0.0,
        alerts=[],
        meter_results=[ok],
    )
    assert rep.successful() is True
    rep.meter_results.append(bad)
    assert rep.successful() is False
