"""Rich-formatted logger with a fallback to plain stdout."""

from __future__ import annotations

import logging
import sys
from typing import Optional

try:
    from rich.logging import RichHandler

    _RICH = True
except Exception:  # pragma: no cover - defensive fallback
    _RICH = False


_INSTALLED: dict[str, logging.Logger] = {}


def get_logger(name: str = "tokenmeter", level: str = "INFO") -> logging.Logger:
    """Return a singleton logger configured for rich output."""

    if name in _INSTALLED:
        return _INSTALLED[name]
    logger = logging.getLogger(name)
    logger.setLevel(level)
    logger.handlers.clear()
    if _RICH:
        handler: logging.Handler = RichHandler(
            rich_tracebacks=True,
            show_time=True,
            show_level=True,
            show_path=False,
            markup=True,
        )
        handler.setFormatter(logging.Formatter("%(message)s"))
    else:  # pragma: no cover
        handler = logging.StreamHandler(stream=sys.stdout)
        handler.setFormatter(
            logging.Formatter("%(asctime)s %(levelname)s %(name)s :: %(message)s")
        )
    logger.addHandler(handler)
    logger.propagate = False
    _INSTALLED[name] = logger
    return logger


def set_level(level: str, name: Optional[str] = None) -> None:
    if name:
        logging.getLogger(name).setLevel(level)
    else:
        for lg in _INSTALLED.values():
            lg.setLevel(level)
