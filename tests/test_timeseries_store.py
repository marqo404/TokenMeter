"""Tests for src.meters.timeseries_store.TimeseriesStoreMeter."""

from __future__ import annotations

from datetime import timedelta

from src.meters import TimeseriesStoreMeter
from src.models import MeterContext, MeterStatus
from src.storage import SqliteDB


def _ctx(fixed_now, points):
    ctx = MeterContext(
        window_start=fixed_now - timedelta(days=7),
        window_end=fixed_now,
    )
    ctx.normalized_points = list(points)
    return ctx


def test_run_writes_points_to_db(fixed_now, sample_points):
    db = SqliteDB(":memory:")
    try:
        ctx = _ctx(fixed_now, sample_points)
        m = TimeseriesStoreMeter(db)
        result = m.run(ctx)
        assert result.status == MeterStatus.SUCCESS
        assert result.items_out == len(sample_points)
    finally:
        db.close()


def test_run_populates_aggregates_from_db(fixed_now, sample_points):
    db = SqliteDB(":memory:")
    try:
        ctx = _ctx(fixed_now, sample_points)
        TimeseriesStoreMeter(db).run(ctx)
        assert "mimo" in ctx.aggregates
        assert ctx.aggregates["mimo"]["cost_usd"] > 0
    finally:
        db.close()


def test_daily_sparkline_returns_unicode(fixed_now, sample_points):
    ctx = _ctx(fixed_now, sample_points)
    out = TimeseriesStoreMeter._daily_sparkline(ctx)
    assert isinstance(out, str)
    assert any(ch in "▁▂▃▄▅▆▇█" for ch in out)


def test_daily_sparkline_empty_for_no_points(fixed_now):
    ctx = _ctx(fixed_now, [])
    assert TimeseriesStoreMeter._daily_sparkline(ctx) == ""


def test_merge_aggregates_prefers_db_when_present():
    in_mem = {"mimo": {"cost_usd": 10.0, "tokens": 100, "records": 1}}
    db_agg = {"mimo": {"cost_usd": 20.0, "tokens": 200, "records": 2}}
    out = TimeseriesStoreMeter._merge_aggregates(in_mem, db_agg)
    assert out["mimo"]["cost_usd"] == 20.0
    assert out["mimo"]["tokens"] == 200


def test_merge_aggregates_falls_back_to_memory():
    in_mem = {"mimo": {"cost_usd": 10.0, "tokens": 100, "records": 1}}
    out = TimeseriesStoreMeter._merge_aggregates(in_mem, {})
    assert out["mimo"]["cost_usd"] == 10.0


def test_run_idempotent_writes_no_duplicates(fixed_now, sample_points):
    db = SqliteDB(":memory:")
    try:
        ctx = _ctx(fixed_now, sample_points)
        m = TimeseriesStoreMeter(db)
        first = m.run(ctx)
        # running again on same ctx writes no new rows due to unique constraint
        second = m.run(ctx)
        assert first.items_out == len(sample_points)
        assert second.items_out == 0
    finally:
        db.close()


def test_run_with_no_points_returns_degraded(fixed_now):
    db = SqliteDB(":memory:")
    try:
        ctx = _ctx(fixed_now, [])
        result = TimeseriesStoreMeter(db).run(ctx)
        assert result.status == MeterStatus.DEGRADED
    finally:
        db.close()
