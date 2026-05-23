"""Tests for src.budgets — rules, evaluator, forecaster."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from src.budgets import (
    BudgetRule,
    burn_rate,
    evaluate_rules,
    ewma_eom,
    linear_eom,
    project_per_provider,
)
from src.budgets.forecaster import days_in_month
from src.budgets.rules import _severity_for
from src.models import (
    AlertSeverity,
    BillingPoint,
    Budget,
    BudgetPeriod,
)


# -- rules ------------------------------------------------------------------


def test_budget_rule_from_budget_with_hard_cap_includes_eom_projection():
    b = Budget(provider="mimo", period=BudgetPeriod.MONTHLY, hard_cap_usd=2000.0)
    rules = BudgetRule.from_budget(b)
    kinds = {r.kind for r in rules}
    # hard_cap always paired with project_eom
    assert "hard_cap" in kinds
    assert "project_eom" in kinds


def test_budget_rule_from_budget_full_set():
    b = Budget(
        provider="mimo",
        period=BudgetPeriod.MONTHLY,
        hard_cap_usd=2000.0,
        daily_cap_usd=120.0,
        percent_of_total=60.0,
    )
    kinds = {r.kind for r in BudgetRule.from_budget(b)}
    assert kinds == {"hard_cap", "project_eom", "daily_cap", "percent_of_total"}


def test_budget_rule_no_caps_returns_empty():
    b = Budget(provider="mimo", period=BudgetPeriod.MONTHLY)
    assert BudgetRule.from_budget(b) == []


def test_severity_for_thresholds():
    assert _severity_for(0.5) == AlertSeverity.INFO
    assert _severity_for(0.9) == AlertSeverity.WARN
    assert _severity_for(1.05) == AlertSeverity.HIGH
    assert _severity_for(1.5) == AlertSeverity.CRITICAL


# -- evaluator --------------------------------------------------------------


def test_evaluate_rules_with_no_points_returns_empty():
    rules = BudgetRule.from_budget(
        Budget(provider="mimo", period=BudgetPeriod.MONTHLY, hard_cap_usd=1000.0)
    )
    out = evaluate_rules(rules, [], window_days=7.0, eom_projection={})
    assert out == []


def test_evaluate_rules_detects_hard_cap_breach(fixed_now):
    # one billing point that exceeds the cap
    points = [
        BillingPoint(
            provider="mimo",
            model="mimo-v2.5-pro",
            tokens_in=0,
            tokens_out=0,
            cost_usd=2500.0,
            timestamp=fixed_now,
            invoice_id="i1",
        )
    ]
    rules = BudgetRule.from_budget(
        Budget(provider="mimo", period=BudgetPeriod.MONTHLY, hard_cap_usd=1000.0)
    )
    alerts = evaluate_rules(
        rules,
        points,
        window_days=7.0,
        eom_projection={"mimo": 2500.0},
        now=fixed_now,
    )
    # at least the hard_cap rule fires
    rules_fired = {a.rule for a in alerts}
    assert any("hard_cap" in r for r in rules_fired)
    # severity escalates
    assert any(a.severity in (AlertSeverity.CRITICAL, AlertSeverity.HIGH) for a in alerts)


def test_evaluate_rules_under_threshold_silent(fixed_now):
    points = [
        BillingPoint(
            provider="mimo",
            model="mimo-flash",
            tokens_in=10,
            tokens_out=10,
            cost_usd=10.0,
            timestamp=fixed_now,
            invoice_id="i1",
        )
    ]
    rules = BudgetRule.from_budget(
        Budget(provider="mimo", period=BudgetPeriod.MONTHLY, hard_cap_usd=1000.0)
    )
    alerts = evaluate_rules(
        rules, points, window_days=7.0, eom_projection={"mimo": 50.0}, now=fixed_now
    )
    assert alerts == []


# -- forecaster -------------------------------------------------------------


def test_linear_eom_basic_extrapolation():
    # spend $100 over 10 days -> $300 over 30 days
    assert linear_eom(100.0, 10, 30) == 300.0


def test_linear_eom_zero_day_returns_zero():
    assert linear_eom(100.0, 0, 30) == 0.0


def test_ewma_eom_returns_non_negative():
    out = ewma_eom([10.0, 12.0, 14.0, 16.0], days_total=30)
    assert out >= 0


def test_ewma_eom_empty_returns_zero():
    assert ewma_eom([], days_total=30) == 0.0


def test_burn_rate_average_per_day(fixed_now):
    points = [
        BillingPoint(
            provider="mimo",
            model="mimo-flash",
            tokens_in=0,
            tokens_out=0,
            cost_usd=70.0,
            timestamp=fixed_now,
            invoice_id="i",
        ),
    ]
    # $70 across a 7-day window = $10/day
    assert burn_rate(points, 7.0) == 10.0


def test_burn_rate_zero_window_returns_zero():
    assert burn_rate([], 0.0) == 0.0


def test_days_in_month_known_values():
    assert days_in_month(datetime(2025, 1, 1, tzinfo=timezone.utc)) == 31
    assert days_in_month(datetime(2025, 2, 1, tzinfo=timezone.utc)) == 28
    assert days_in_month(datetime(2024, 2, 1, tzinfo=timezone.utc)) == 29  # leap


def test_project_per_provider_returns_keyed_dict(fixed_now):
    base = fixed_now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    points = [
        BillingPoint(
            provider="mimo",
            model="mimo-flash",
            tokens_in=0,
            tokens_out=0,
            cost_usd=10.0,
            timestamp=base + timedelta(days=i),
            invoice_id=f"x-{i}",
        )
        for i in range(5)
    ]
    out = project_per_provider(points, when=base + timedelta(days=5))
    assert "mimo" in out
    assert out["mimo"] >= 0
