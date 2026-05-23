"""TokenMeter CLI — `tokenmeter sync|report|alerts|budget|providers|watch`.

Single click.Group. Heavy lifting lives in MeterDirector; the CLI is a
thin shell that handles flag parsing, output format selection, and exit
codes. No real network or file IO outside what the reporters need.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Optional

import click
from rich.console import Console

from .director import MeterDirector
from .models import Budget, BudgetPeriod
from .reports import ConsoleReporter, JsonReporter, MarkdownReporter
from .utils.config import load_config
from .utils.logger import get_logger, set_level


_DEFAULT_CONFIG = Path(__file__).parent.parent / "config" / "default.yaml"
console = Console()
log = get_logger("tokenmeter.cli")


def _build_director(
    config_path: Optional[str], db_path: Optional[str]
) -> MeterDirector:
    cfg = load_config(config_path or str(_DEFAULT_CONFIG))
    storage_cfg = cfg.get("storage", {}) if cfg else {}
    resolved_db = db_path or storage_cfg.get("db_path", ":memory:")
    return MeterDirector(db_path=resolved_db, config=cfg)


# ---------------------------------------------------------------------------
# top-level group


@click.group(help="TokenMeter — 7-module LLM token spend dashboard.")
@click.option("--config", "config_path", type=click.Path(exists=False), default=None)
@click.option("--db", "db_path", default=None, help="Override SQLite path.")
@click.option("--log-level", default="INFO", show_default=True)
@click.pass_context
def cli(ctx: click.Context, config_path: Optional[str], db_path: Optional[str], log_level: str) -> None:
    set_level(log_level)
    ctx.ensure_object(dict)
    ctx.obj["config_path"] = config_path
    ctx.obj["db_path"] = db_path


# ---------------------------------------------------------------------------
# sync


@cli.command(help="Pull provider usage and persist to the timeseries store.")
@click.option("--window", default="7d", show_default=True)
@click.pass_context
def sync(ctx: click.Context, window: str) -> None:
    director = _build_director(ctx.obj["config_path"], ctx.obj["db_path"])
    try:
        report = director.sync_now(window=window)
    finally:
        director.close()
    console.print(
        f"synced [bold]{len(report.normalized_points)}[/] points :: "
        f"[bold]{len(report.per_provider)}[/] providers :: "
        f"total=[bold]${report.total_cost_usd:,.2f}[/]"
    )


# ---------------------------------------------------------------------------
# report


@cli.command(help="Render a spend report (markdown / json / console).")
@click.option("--window", default="7d", show_default=True)
@click.option(
    "--format",
    "fmt",
    type=click.Choice(["markdown", "json", "console"]),
    default="console",
    show_default=True,
)
@click.option("--output", "output", type=click.Path(), default=None)
@click.pass_context
def report(ctx: click.Context, window: str, fmt: str, output: Optional[str]) -> None:
    director = _build_director(ctx.obj["config_path"], ctx.obj["db_path"])
    try:
        rpt = director.run_once(window=window)
    finally:
        director.close()
    if fmt == "console":
        ConsoleReporter(console=console).render(rpt)
        return
    rendered = (
        MarkdownReporter().render(rpt) if fmt == "markdown" else JsonReporter().render(rpt)
    )
    if output:
        Path(output).write_text(rendered, encoding="utf-8")
        console.print(f"wrote {fmt} report -> [bold]{output}[/]")
    else:
        click.echo(rendered)


# ---------------------------------------------------------------------------
# alerts


@cli.group(help="Inspect alerts.")
def alerts() -> None: ...


@alerts.command("list", help="List recent alerts from the timeseries DB.")
@click.option("--limit", default=20, show_default=True)
@click.pass_context
def alerts_list(ctx: click.Context, limit: int) -> None:
    director = _build_director(ctx.obj["config_path"], ctx.obj["db_path"])
    try:
        rows = director.db.recent_alerts(limit=limit)
    finally:
        director.close()
    if not rows:
        console.print("[dim]no alerts on file[/]")
        return
    for row in rows:
        console.print(
            f"[bold]{row['triggered_at']}[/] [{row['severity']}] "
            f"{row['rule']} :: {row['message']}"
        )


# ---------------------------------------------------------------------------
# budget


@cli.group(help="Manage budgets.")
def budget() -> None: ...


@budget.command("add", help="Add or update a budget for a provider.")
@click.argument("provider")
@click.option("--hard-cap", "hard_cap", type=float, default=None)
@click.option("--daily-cap", "daily_cap", type=float, default=None)
@click.option("--percent-of-total", "percent_of_total", type=float, default=None)
@click.option(
    "--period",
    type=click.Choice([p.value for p in BudgetPeriod]),
    default=BudgetPeriod.MONTHLY.value,
    show_default=True,
)
@click.option("--label", default="")
@click.pass_context
def budget_add(
    ctx: click.Context,
    provider: str,
    hard_cap: Optional[float],
    daily_cap: Optional[float],
    percent_of_total: Optional[float],
    period: str,
    label: str,
) -> None:
    if hard_cap is None and daily_cap is None and percent_of_total is None:
        raise click.UsageError(
            "Provide at least one of --hard-cap, --daily-cap, --percent-of-total."
        )
    director = _build_director(ctx.obj["config_path"], ctx.obj["db_path"])
    try:
        b = Budget(
            provider=provider,
            period=BudgetPeriod(period),
            hard_cap_usd=hard_cap,
            daily_cap_usd=daily_cap,
            percent_of_total=percent_of_total,
            label=label,
        )
        director.add_budget(b)
    finally:
        director.close()
    console.print(f"saved budget for [bold]{provider}[/] period={period}")


# ---------------------------------------------------------------------------
# providers


@cli.group(help="Inspect provider adapters.")
def providers() -> None: ...


@providers.command("list", help="List provider adapters and tracked models.")
@click.pass_context
def providers_list(ctx: click.Context) -> None:
    director = _build_director(ctx.obj["config_path"], ctx.obj["db_path"])
    try:
        summary = director.meters[0].adapter_summary()
    finally:
        director.close()
    for name, info in summary.items():
        flag = " [bold magenta](flagship)[/]" if name == "mimo" else ""
        console.print(f"[bold]{name}{flag}[/] -> {info['class']} :: {info['models']}")


# ---------------------------------------------------------------------------
# watch


@cli.command(help="Run the pipeline in a sync poll loop.")
@click.option("--interval", default=60, show_default=True, type=int)
@click.option("--window", default="1h", show_default=True)
@click.option("--iterations", default=None, type=int, help="Cap loop iterations (testing).")
@click.pass_context
def watch(ctx: click.Context, interval: int, window: str, iterations: Optional[int]) -> None:
    director = _build_director(ctx.obj["config_path"], ctx.obj["db_path"])
    try:
        director.tail(window=window, interval_seconds=interval, max_iterations=iterations)
    except KeyboardInterrupt:  # pragma: no cover - interactive
        console.print("[dim]watch interrupted[/]")
    finally:
        director.close()


# ---------------------------------------------------------------------------
# stats


@cli.command(help="Print director stats as JSON.")
@click.pass_context
def stats(ctx: click.Context) -> None:
    director = _build_director(ctx.obj["config_path"], ctx.obj["db_path"])
    try:
        click.echo(json.dumps(director.stats(), indent=2))
    finally:
        director.close()


# ---------------------------------------------------------------------------


def main() -> int:
    """Console entry point."""

    try:
        cli(standalone_mode=False)
    except click.ClickException as exc:
        exc.show()
        return exc.exit_code
    except SystemExit as exc:  # pragma: no cover - click standalone path
        return int(exc.code or 0)
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
