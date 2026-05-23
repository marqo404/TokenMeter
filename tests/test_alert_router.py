"""Tests for src.meters.alert_router.AlertRouterMeter."""

from __future__ import annotations

from datetime import timedelta

from src.alerts.sinks import WebhookSink
from src.meters import AlertRouterMeter
from src.models import (
    Alert,
    AlertSeverity,
    BillingPoint,
    MeterContext,
    MeterStatus,
)


def _ctx(fixed_now, points=None, alerts=None):
    ctx = MeterContext(
        window_start=fixed_now - timedelta(days=7),
        window_end=fixed_now,
    )
    ctx.normalized_points = list(points or [])
    ctx.alerts = list(alerts or [])
    return ctx


def test_run_returns_success(fixed_now, sample_points):
    ctx = _ctx(fixed_now, points=sample_points)
    result = AlertRouterMeter().run(ctx)
    assert result.status in (MeterStatus.SUCCESS, MeterStatus.DEGRADED)


def test_alerts_routed_to_sinks(fixed_now, sample_points, sample_alerts):
    sink = WebhookSink()
    ctx = _ctx(fixed_now, points=sample_points, alerts=sample_alerts)
    m = AlertRouterMeter(sinks=[sink])
    m.run(ctx)
    # only WARN and above are actionable; we have warn + critical
    assert len(sink.dispatched) == 2


def test_critical_alert_promotes_status_to_degraded(fixed_now, sample_alerts):
    ctx = _ctx(fixed_now, alerts=sample_alerts)
    result = AlertRouterMeter().run(ctx)
    assert result.status == MeterStatus.DEGRADED


def test_detect_anomalies_returns_list(fixed_now, sample_points):
    ctx = _ctx(fixed_now, points=sample_points)
    out = AlertRouterMeter()._detect_anomalies(ctx)
    assert isinstance(out, list)


def test_detect_anomalies_below_min_points_returns_empty(fixed_now):
    ctx = _ctx(fixed_now, points=[])
    assert AlertRouterMeter()._detect_anomalies(ctx) == []


def test_alerts_have_required_fields(fixed_now, sample_points, sample_alerts):
    ctx = _ctx(fixed_now, points=sample_points, alerts=list(sample_alerts))
    AlertRouterMeter().run(ctx)
    for a in ctx.alerts:
        assert isinstance(a.severity, AlertSeverity)
        assert a.message
        assert a.provider
