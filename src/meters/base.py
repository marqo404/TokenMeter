"""Meter base class — sync run(ctx) interface, lifecycle hooks."""

from __future__ import annotations

import time
import traceback
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Dict, Optional

from ..models import MeterContext, MeterResult, MeterStatus
from ..utils.logger import get_logger


@dataclass(frozen=True)
class MeterMeta:
    """Static descriptor each Meter exposes via the `meta` property."""

    name: str
    description: str
    consumes: tuple[str, ...] = ()
    produces: tuple[str, ...] = ()


class Meter(ABC):
    """Sync pipeline unit. Subclasses override `run(ctx)`.

    The base class wraps `run` with timing, lifecycle hooks (`before_run`,
    `after_run`, `on_error`), and produces a `MeterResult` receipt that the
    MeterDirector aggregates into the final SpendReport.
    """

    #: Human-readable name. Defaults to the class name when unset.
    name: str = ""

    def __init__(self, *, config: Optional[Dict[str, Any]] = None) -> None:
        self.config = dict(config or {})
        self._log = get_logger(f"tokenmeter.meters.{self.name or self.__class__.__name__}")

    # ------------------------------------------------------------------
    @property
    def meta(self) -> MeterMeta:
        """Override in subclasses for richer descriptions."""

        return MeterMeta(
            name=self.name or self.__class__.__name__,
            description=self.__doc__ or "",
        )

    # ------------------------------------------------------------------
    # subclass surface

    @abstractmethod
    def run(self, ctx: MeterContext) -> MeterResult:
        """Execute the meter's work against the shared context.

        Implementations should mutate `ctx` in-place and return a populated
        MeterResult. The MeterDirector handles status promotion, but each
        Meter is encouraged to fill `items_in` / `items_out` for visibility.
        """

    def before_run(self, ctx: MeterContext) -> None:  # pragma: no cover - hook
        """Hook fired before run executes. Default: no-op."""

    def after_run(self, ctx: MeterContext, result: MeterResult) -> None:  # pragma: no cover
        """Hook fired after run completes successfully. Default: no-op."""

    def on_error(self, ctx: MeterContext, exc: Exception) -> None:  # pragma: no cover
        """Hook fired when run raises. Default: log to debug."""

        self._log.debug("meter %s failed: %s", self.meta.name, exc)

    # ------------------------------------------------------------------
    # public driver used by MeterDirector

    def execute(self, ctx: MeterContext) -> MeterResult:
        """Run this meter with timing + lifecycle hooks + error containment."""

        meta = self.meta
        self._log.debug("starting meter=%s", meta.name)
        start = time.perf_counter()
        try:
            self.before_run(ctx)
            result = self.run(ctx)
        except Exception as exc:  # noqa: BLE001 - we capture for the receipt
            duration_ms = (time.perf_counter() - start) * 1000.0
            tb = traceback.format_exc(limit=5)
            self.on_error(ctx, exc)
            self._log.error("meter %s failed: %s", meta.name, exc)
            return MeterResult(
                meter=meta.name,
                status=MeterStatus.FAILED,
                duration_ms=duration_ms,
                error=tb,
            )
        else:
            if result.duration_ms <= 0:
                result.duration_ms = (time.perf_counter() - start) * 1000.0
            if not result.meter:
                result.meter = meta.name
            self.after_run(ctx, result)
            self._log.debug(
                "meter %s status=%s in/out=%s/%s",
                meta.name,
                result.status.value,
                result.items_in,
                result.items_out,
            )
            return result
