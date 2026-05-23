"""Module entry point — `python -m src` runs the CLI."""

from .cli import main

if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
