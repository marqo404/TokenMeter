"""Rich-console reporter — produces the dashboard table."""

from __future__ import annotations

from typing import Iterable

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from ..alerts.severity import color_for
from ..models import SpendReport
from ..utils.money import format_usd, short_money


class ConsoleReporter:
    """Renders a SpendReport into a rich console panel + table."""

    def __init__(self, console: Console | None = None) -> None:
        self._console = console or Console()

    def render(self, report: SpendReport) -> None:
        self._console.print(self._panel(report))
        self._console.print(self._provider_table(report))
        if report.alerts:
            self._console.print(self._alert_table(report.alerts))
        if report.meter_results:
            self._console.print(self._meter_table(report))

    # ------------------------------------------------------------------
    def _panel(self, report: SpendReport) -> Panel:
        body = (
            f"[bold]Window[/]: {report.window_start.date()} → "
            f"{report.window_end.date()}\n"
            f"[bold]Total spend[/]: {format_usd(report.total_cost_usd)}  "
            f"[bold]Tokens[/]: {short_money(report.total_tokens).replace('$','')}\n"
            f"[bold]Burn rate[/]: {format_usd(report.burn_rate_per_day)}/day  "
            f"[bold]EOM[/]: {format_usd(report.eom_projection_usd)}\n"
            f"[bold]Trend[/]: {report.sparkline or '—'}"
        )
        return Panel(body, title="TokenMeter", border_style="cyan", expand=False)

    def _provider_table(self, report: SpendReport) -> Table:
        table = Table(title="Provider Breakdown", header_style="bold cyan", expand=False)
        table.add_column("Provider")
        table.add_column("Spend", justify="right")
        table.add_column("Tokens", justify="right")
        table.add_column("Records", justify="right")
        rows: Iterable = sorted(
            report.per_provider.items(),
            key=lambda kv: kv[1].get("cost_usd", 0.0),
            reverse=True,
        )
        for provider, stats in rows:
            label = provider
            if provider == "mimo":
                label = "[bold magenta]mimo[/] (flagship)"
            table.add_row(
                label,
                format_usd(stats.get("cost_usd", 0.0)),
                short_money(stats.get("tokens", 0)).replace("$", ""),
                str(int(stats.get("records", 0))),
            )
        return table

    def _alert_table(self, alerts) -> Table:
        table = Table(title="Alerts", header_style="bold yellow", expand=False)
        table.add_column("Severity")
        table.add_column("Provider")
        table.add_column("Rule")
        table.add_column("Message")
        for alert in alerts:
            color = color_for(alert.severity)
            table.add_row(
                f"[{color}]{alert.severity.value.upper()}[/]",
                alert.provider,
                alert.rule,
                alert.message,
            )
        return table

    def _meter_table(self, report: SpendReport) -> Table:
        table = Table(title="Meter Pipeline", header_style="bold green", expand=False)
        table.add_column("Meter")
        table.add_column("Status")
        table.add_column("Duration (ms)", justify="right")
        table.add_column("In/Out", justify="right")
        for r in report.meter_results:
            table.add_row(
                r.meter,
                r.status.value,
                f"{r.duration_ms:.1f}",
                f"{r.items_in} / {r.items_out}",
            )
        return table
