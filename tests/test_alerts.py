"""Tests for src.alerts — sinks + severity grading."""

from __future__ import annotations

import json

from src.alerts.severity import color_for, grade, is_actionable
from src.alerts.sinks import (
    AlertSink,
    ConsoleSink,
    FileSink,
    WebhookSink,
    build_sinks,
)
from src.models import AlertSeverity


# -- severity ---------------------------------------------------------------


def test_grade_below_warn_returns_info():
    assert grade(0.5) == AlertSeverity.INFO


def test_grade_warn_threshold():
    assert grade(0.9) == AlertSeverity.WARN


def test_grade_high_at_one():
    assert grade(1.0) == AlertSeverity.HIGH


def test_grade_critical_at_quarter_over():
    assert grade(1.25) == AlertSeverity.CRITICAL
    assert grade(2.0) == AlertSeverity.CRITICAL


def test_is_actionable_warn_and_above():
    assert is_actionable(AlertSeverity.WARN) is True
    assert is_actionable(AlertSeverity.HIGH) is True
    assert is_actionable(AlertSeverity.CRITICAL) is True
    assert is_actionable(AlertSeverity.INFO) is False


def test_color_for_returns_string_per_severity():
    for sev in AlertSeverity:
        assert isinstance(color_for(sev), str)
        assert color_for(sev)  # non-empty


# -- sinks ------------------------------------------------------------------


def test_console_sink_emit_returns_count(sample_alerts, capsys):
    sink = ConsoleSink()
    n = sink.emit(sample_alerts)
    assert n == len(sample_alerts)


def test_file_sink_writes_jsonl(tmp_path, sample_alerts):
    target = tmp_path / "alerts.log"
    sink = FileSink(target)
    n = sink.emit(sample_alerts[:1])
    assert n == 1
    body = target.read_text(encoding="utf-8").strip().splitlines()
    assert len(body) == 1
    parsed = json.loads(body[0])
    assert parsed["severity"] == "info"


def test_file_sink_empty_alerts_is_noop(tmp_path):
    target = tmp_path / "alerts.log"
    sink = FileSink(target)
    assert sink.emit([]) == 0
    # file should not be created since we early-return
    assert not target.exists()


def test_webhook_sink_records_dispatched(sample_alerts, capsys):
    sink = WebhookSink()
    n = sink.emit(sample_alerts)
    assert n == len(sample_alerts)
    assert len(sink.dispatched) == n
    assert sink.dispatched[0]["target"] == sink.url


def test_webhook_sink_empty_returns_zero():
    sink = WebhookSink()
    assert sink.emit([]) == 0


def test_build_sinks_default_console_only():
    sinks = build_sinks({})
    assert any(isinstance(s, ConsoleSink) for s in sinks)


def test_build_sinks_with_file_path(tmp_path):
    path = tmp_path / "out.log"
    sinks = build_sinks({"sinks": {"console": True, "file": str(path)}})
    assert any(isinstance(s, FileSink) for s in sinks)
    assert any(isinstance(s, ConsoleSink) for s in sinks)


def test_build_sinks_with_webhook():
    sinks = build_sinks({"sinks": {"webhook": "https://example.invalid/x"}})
    assert any(isinstance(s, WebhookSink) for s in sinks)


def test_alert_sink_is_abstract():
    # cannot instantiate
    try:
        AlertSink()  # type: ignore[abstract]
    except TypeError:
        return
    assert False, "AlertSink should be abstract"
