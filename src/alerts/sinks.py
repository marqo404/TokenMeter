"""Alert sinks — console, file, webhook stub.

All sinks are sync. The webhook sink is intentionally a printer — the
project rule forbids real outbound HTTP, and the dashboard lives entirely
on synthetic data.
"""

from __future__ import annotations

import json
from abc import ABC, abstractmethod
from pathlib import Path
from typing import List

from rich.console import Console

from ..models import Alert
from .severity import color_for


class AlertSink(ABC):
    """Common contract: emit a list of alerts somewhere."""

    name: str = "base"

    @abstractmethod
    def emit(self, alerts: List[Alert]) -> int:
        """Return number of alerts successfully emitted."""


class ConsoleSink(AlertSink):
    """Pretty-prints alerts via rich.Console with severity colors."""

    name = "console"

    def __init__(self, console: Console | None = None) -> None:
        self._console = console or Console()

    def emit(self, alerts: List[Alert]) -> int:
        for alert in alerts:
            color = color_for(alert.severity)
            self._console.print(
                f"[{color}]{alert.severity.value.upper():<8}[/] "
                f"[bold]{alert.rule}[/] :: {alert.message}"
            )
        return len(alerts)


class FileSink(AlertSink):
    """Appends each alert as a JSON line to a target file."""

    name = "file"

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def emit(self, alerts: List[Alert]) -> int:
        if not alerts:
            return 0
        with self.path.open("a", encoding="utf-8") as fh:
            for alert in alerts:
                fh.write(json.dumps(alert.to_dict(), default=str) + "\n")
        return len(alerts)


class WebhookSink(AlertSink):
    """Webhook stub — prints what would be sent. NO real HTTP."""

    name = "webhook"

    def __init__(self, url: str = "https://example.invalid/hook") -> None:
        self.url = url
        self.dispatched: List[dict] = []

    def emit(self, alerts: List[Alert]) -> int:
        for alert in alerts:
            payload = {"target": self.url, "alert": alert.to_dict()}
            self.dispatched.append(payload)
            print(f"[webhook-stub] -> {self.url} :: {alert.rule} {alert.severity.value}")
        return len(alerts)


def build_sinks(config: dict) -> List[AlertSink]:
    """Construct sinks from the alert config block."""

    sinks: List[AlertSink] = []
    sink_cfg = config.get("sinks", {}) if config else {}
    if sink_cfg.get("console", True):
        sinks.append(ConsoleSink())
    file_path = sink_cfg.get("file")
    if file_path:
        sinks.append(FileSink(file_path))
    webhook_url = sink_cfg.get("webhook")
    if webhook_url:
        sinks.append(WebhookSink(webhook_url))
    if not sinks:
        sinks.append(ConsoleSink())
    return sinks
