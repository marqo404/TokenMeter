"""End-to-end tests for src.director.MeterDirector."""

from __future__ import annotations

from src.director import MeterDirector
from src.models import (
    Budget,
    BudgetPeriod,
    MeterStatus,
    SpendReport,
)


def test_director_instantiates_with_in_memory_db(director_factory):
    d = director_factory()
    assert d.db is not None
    assert len(d.adapters) == 5
    assert len(d.meters) == 7


def test_run_once_returns_spend_report(director_factory):
    d = director_factory()
    report = d.run_once(window="7d")
    assert isinstance(report, SpendReport)


def test_run_once_per_provider_includes_all_five(director_factory):
    d = director_factory()
    report = d.run_once(window="7d")
    assert {"mimo", "openai", "anthropic", "xai", "google"} <= set(report.per_provider.keys())


def test_run_once_total_cost_positive(director_factory):
    d = director_factory()
    report = d.run_once(window="7d")
    assert report.total_cost_usd > 0
    assert report.total_tokens > 0


def test_run_once_seven_meter_results_in_order(director_factory):
    d = director_factory()
    report = d.run_once(window="7d")
    names = [r.meter for r in report.meter_results]
    assert names == [
        "provider_client",
        "billing_fetcher",
        "normalizer",
        "budget_tracker",
        "alert_router",
        "timeseries_store",
        "report_generator",
    ]


def test_run_once_all_meters_succeed_or_degrade(director_factory):
    d = director_factory()
    report = d.run_once(window="7d")
    # No FAILED statuses; SUCCESS or DEGRADED only (degraded happens when an
    # alert critical is fired, which is acceptable on default budgets).
    for r in report.meter_results:
        assert r.status in (MeterStatus.SUCCESS, MeterStatus.DEGRADED)


def test_sync_now_returns_shorter_window(director_factory):
    d = director_factory()
    long_report = d.run_once(window="7d")
    short_report = d.sync_now(window="1d")
    long_span = (long_report.window_end - long_report.window_start).total_seconds()
    short_span = (short_report.window_end - short_report.window_start).total_seconds()
    assert short_span < long_span


def test_stats_returns_expected_keys(director_factory):
    d = director_factory()
    s = d.stats()
    assert {"adapters", "meters", "db_path", "budgets", "sinks"} <= set(s.keys())
    assert len(s["adapters"]) == 5
    assert len(s["meters"]) == 7


def test_add_budget_persists_to_db(director_factory):
    d = director_factory()
    b = Budget(
        provider="mimo",
        period=BudgetPeriod.MONTHLY,
        hard_cap_usd=2000.0,
        label="custom",
    )
    d.add_budget(b)
    rows = d.db.list_budgets()
    assert any(r["provider"] == "mimo" and r["label"] == "custom" for r in rows)


def test_close_is_idempotent(director_factory):
    d = director_factory()
    d.close()
    d.close()  # second close must not raise


def test_context_manager_closes_on_exit():
    with MeterDirector(db_path=":memory:") as d:
        report = d.run_once(window="1d")
        assert isinstance(report, SpendReport)
    # after exit, calling close again is still safe
    d.close()


def test_two_consecutive_run_once_is_idempotent_on_dedupe(director_factory):
    d = director_factory()
    a = d.run_once(window="2d")
    b = d.run_once(window="2d")
    # totals stable across runs since adapters are deterministic and the
    # store dedupes on (invoice_id) via INSERT OR IGNORE
    assert abs(a.total_cost_usd - b.total_cost_usd) < 1e-3


def test_tail_with_max_iterations(director_factory):
    d = director_factory()
    reports = d.tail(window="1d", interval_seconds=1, max_iterations=2)
    assert len(reports) == 2
    assert all(isinstance(r, SpendReport) for r in reports)


def test_run_once_includes_alerts_list(director_factory):
    d = director_factory()
    report = d.run_once(window="7d")
    # alerts list always present (may be empty if defaults aren't breached)
    assert isinstance(report.alerts, list)
