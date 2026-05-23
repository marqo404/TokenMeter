"""Tests for src.reports — markdown, json, console."""

from __future__ import annotations

import io
import json

from rich.console import Console

from src.models import (
    Alert,
    AlertSeverity,
    BillingPoint,
    MeterResult,
    MeterStatus,
    SpendReport,
)
from src.reports.console import ConsoleReporter
from src.reports.jsonexport import JsonReporter
from src.reports.markdown import MarkdownReporter


def _build_report(fixed_now, sample_points, sample_alerts) -> SpendReport:
    per_provider = {}
    for p in sample_points:
        bucket = per_provider.setdefault(
            p.provider, {"cost_usd": 0.0, "tokens": 0, "records": 0}
        )
        bucket["cost_usd"] += p.cost_usd
        bucket["tokens"] += p.total_tokens()
        bucket["records"] += 1
    top_models = [
        {"model": "mimo-v2.5-pro", "provider": "mimo", "cost_usd": 38.0, "tokens": 1_530_000},
        {"model": "gpt-4o", "provider": "openai", "cost_usd": 17.4, "tokens": 750_000},
    ]
    return SpendReport(
        window_start=fixed_now,
        window_end=fixed_now,
        total_cost_usd=sum(s["cost_usd"] for s in per_provider.values()),
        total_tokens=sum(s["tokens"] for s in per_provider.values()),
        per_provider=per_provider,
        top_models=top_models,
        burn_rate_per_day=15.0,
        eom_projection_usd=450.0,
        alerts=sample_alerts,
        meter_results=[
            MeterResult(meter="provider_client", status=MeterStatus.SUCCESS, duration_ms=1.0),
            MeterResult(meter="report_generator", status=MeterStatus.SUCCESS, duration_ms=1.0),
        ],
        normalized_points=list(sample_points),
        sparkline="▁▂▃▅▆█",
        anomalies=[{"provider": "mimo", "score": 2.5, "reason": "high"}],
    )


# -- markdown ---------------------------------------------------------------


def test_markdown_render_contains_header(fixed_now, sample_points, sample_alerts):
    r = _build_report(fixed_now, sample_points, sample_alerts)
    out = MarkdownReporter().render(r)
    assert out.startswith("# ")
    assert "TokenMeter Spend Report" in out


def test_markdown_render_lists_each_provider(fixed_now, sample_points, sample_alerts):
    r = _build_report(fixed_now, sample_points, sample_alerts)
    out = MarkdownReporter().render(r)
    for provider in r.per_provider:
        assert provider in out


def test_markdown_render_includes_alerts_section(fixed_now, sample_points, sample_alerts):
    r = _build_report(fixed_now, sample_points, sample_alerts)
    out = MarkdownReporter().render(r)
    assert "Alerts" in out
    assert "CRITICAL" in out


def test_markdown_render_handles_empty_per_provider(fixed_now):
    r = SpendReport(
        window_start=fixed_now,
        window_end=fixed_now,
        total_cost_usd=0.0,
        total_tokens=0,
        per_provider={},
        top_models=[],
        burn_rate_per_day=0.0,
        eom_projection_usd=0.0,
        alerts=[],
        meter_results=[],
    )
    out = MarkdownReporter().render(r)
    assert "Provider Breakdown" in out  # section still rendered, just empty


# -- json -------------------------------------------------------------------


def test_json_render_returns_valid_json(fixed_now, sample_points, sample_alerts):
    r = _build_report(fixed_now, sample_points, sample_alerts)
    out = JsonReporter().render(r)
    parsed = json.loads(out)
    assert "per_provider" in parsed
    assert "total_cost_usd" in parsed
    assert isinstance(parsed["alerts"], list)


def test_json_to_dict_keys(fixed_now, sample_points, sample_alerts):
    r = _build_report(fixed_now, sample_points, sample_alerts)
    d = JsonReporter().to_dict(r)
    assert {"per_provider", "total_cost_usd", "alerts", "meter_results"} <= set(d.keys())


def test_json_render_indent_zero_compact(fixed_now, sample_points, sample_alerts):
    r = _build_report(fixed_now, sample_points, sample_alerts)
    compact = JsonReporter().render(r, indent=0)
    pretty = JsonReporter().render(r, indent=2)
    assert len(pretty) >= len(compact)


# -- console ----------------------------------------------------------------


def test_console_reporter_render_does_not_raise(fixed_now, sample_points, sample_alerts):
    r = _build_report(fixed_now, sample_points, sample_alerts)
    buf = io.StringIO()
    console = Console(file=buf, width=120, record=False, force_terminal=False)
    ConsoleReporter(console=console).render(r)
    output = buf.getvalue()
    assert "TokenMeter" in output
    assert "Provider Breakdown" in output
