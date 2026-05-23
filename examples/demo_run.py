"""Demo: build a MeterDirector against in-memory SQLite, print a console report."""

from __future__ import annotations

from rich.console import Console

from src.director import MeterDirector
from src.reports import ConsoleReporter, MarkdownReporter


def main() -> None:
    console = Console()
    director = MeterDirector(db_path=":memory:")
    try:
        report = director.run_once(window="7d")
    finally:
        director.close()

    console.rule("[bold cyan]TokenMeter demo run[/]")
    ConsoleReporter(console=console).render(report)

    console.rule("[bold cyan]Markdown export[/]")
    console.print(MarkdownReporter().render(report))


if __name__ == "__main__":
    main()
