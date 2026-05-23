"""Severity grading helpers used by AlertRouterMeter."""

from __future__ import annotations

from ..models import AlertSeverity


SEVERITY_ORDER = (
    AlertSeverity.INFO,
    AlertSeverity.WARN,
    AlertSeverity.HIGH,
    AlertSeverity.CRITICAL,
)


def grade(ratio: float) -> AlertSeverity:
    """Translate a ratio (current/threshold) into an AlertSeverity."""

    if ratio >= 1.25:
        return AlertSeverity.CRITICAL
    if ratio >= 1.0:
        return AlertSeverity.HIGH
    if ratio >= 0.85:
        return AlertSeverity.WARN
    return AlertSeverity.INFO


def is_actionable(severity: AlertSeverity) -> bool:
    """Anything WARN or above counts as actionable for routing."""

    return SEVERITY_ORDER.index(severity) >= SEVERITY_ORDER.index(AlertSeverity.WARN)


def color_for(severity: AlertSeverity) -> str:
    """Map severity to a rich console color tag."""

    return {
        AlertSeverity.INFO: "cyan",
        AlertSeverity.WARN: "yellow",
        AlertSeverity.HIGH: "magenta",
        AlertSeverity.CRITICAL: "bold red",
    }[severity]
