"""Tests for src.storage.sqlite_db."""

from __future__ import annotations

from datetime import timedelta

from src.models import BudgetPeriod
from src.storage import SqliteDB


def test_sqlitedb_opens_in_memory(tmp_db: SqliteDB):
    # smoke — can run a trivial query against the schema
    cur = tmp_db._conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
    )
    tables = {row[0] for row in cur.fetchall()}
    assert {"billing_points", "budgets", "alerts"}.issubset(tables)


def test_write_points_empty_returns_zero(tmp_db: SqliteDB):
    assert tmp_db.write_points([]) == 0


def test_write_points_round_trip(tmp_db: SqliteDB, sample_points, fixed_now):
    inserted = tmp_db.write_points(sample_points)
    assert inserted == len(sample_points)
    rows = tmp_db.query_range(fixed_now - timedelta(days=14), fixed_now + timedelta(days=1))
    assert len(rows) == len(sample_points)
    assert {r.provider for r in rows} == {p.provider for p in sample_points}


def test_query_range_filters_by_provider(tmp_db: SqliteDB, sample_points, fixed_now):
    tmp_db.write_points(sample_points)
    rows = tmp_db.query_range(
        fixed_now - timedelta(days=14),
        fixed_now + timedelta(days=1),
        provider="mimo",
    )
    assert len(rows) > 0
    assert all(r.provider == "mimo" for r in rows)


def test_aggregate_by_provider_returns_cost_and_tokens(tmp_db: SqliteDB, sample_points, fixed_now):
    tmp_db.write_points(sample_points)
    agg = tmp_db.aggregate_by_provider(
        fixed_now - timedelta(days=14), fixed_now + timedelta(days=1)
    )
    assert "mimo" in agg
    assert agg["mimo"]["cost_usd"] > 0
    assert agg["mimo"]["tokens"] > 0
    assert agg["mimo"]["records"] >= 1


def test_upsert_and_list_budgets(tmp_db: SqliteDB, sample_budget):
    tmp_db.upsert_budget(sample_budget)
    rows = tmp_db.list_budgets()
    assert len(rows) == 1
    assert rows[0]["provider"] == "mimo"
    assert rows[0]["period"] == "monthly"
    assert rows[0]["hard_cap_usd"] == 2000.0


def test_upsert_budget_updates_existing(tmp_db: SqliteDB, sample_budget):
    tmp_db.upsert_budget(sample_budget)
    sample_budget.hard_cap_usd = 9999.0
    tmp_db.upsert_budget(sample_budget)
    rows = tmp_db.list_budgets()
    assert len(rows) == 1
    assert rows[0]["hard_cap_usd"] == 9999.0


def test_write_alerts_and_recent_alerts_round_trip(tmp_db: SqliteDB, sample_alerts):
    inserted = tmp_db.write_alerts(sample_alerts)
    assert inserted == len(sample_alerts)
    recent = tmp_db.recent_alerts(limit=10)
    assert len(recent) == len(sample_alerts)
    severities = {r["severity"] for r in recent}
    assert severities == {"info", "warn", "critical"}


def test_write_alerts_empty_returns_zero(tmp_db: SqliteDB):
    assert tmp_db.write_alerts([]) == 0


def test_vacuum_runs_without_error(tmp_db: SqliteDB, sample_points):
    tmp_db.write_points(sample_points)
    tmp_db.vacuum()  # should not raise


def test_close_is_idempotent(tmp_db: SqliteDB):
    tmp_db.close()
    tmp_db.close()  # second close is safe


def test_write_points_threadlock_serial_calls(tmp_db: SqliteDB, sample_points):
    a = tmp_db.write_points(sample_points)
    # second call dedupes via INSERT OR IGNORE on the unique index, so 0 new rows
    b = tmp_db.write_points(sample_points)
    assert a == len(sample_points)
    assert b == 0
