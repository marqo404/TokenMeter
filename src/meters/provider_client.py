"""ProviderClientMeter — fans out to 5 provider adapters sequentially.

This meter is the only place that talks to ProviderAdapters. Other meters
read from `ctx.raw_usage`. The dispatch is sync and ordered (MiMo first)
because the project brief calls for an all-sync architecture; the slight
serial cost is offset by adapter-level determinism and zero network IO.
"""

from __future__ import annotations

from typing import List, Optional

from ..models import MeterContext, MeterResult, MeterStatus, ProviderUsage
from ..providers import ProviderAdapter, build_default_adapters
from .base import Meter, MeterMeta


class ProviderClientMeter(Meter):
    """First meter in the pipeline. Fetches raw usage from every provider."""

    name = "provider_client"

    def __init__(
        self,
        *,
        adapters: Optional[List[ProviderAdapter]] = None,
        config: Optional[dict] = None,
    ) -> None:
        super().__init__(config=config)
        self.adapters = adapters or build_default_adapters()

    @property
    def meta(self) -> MeterMeta:
        return MeterMeta(
            name=self.name,
            description="Dispatch ProviderAdapters and collect ProviderUsage records.",
            produces=("ctx.raw_usage",),
        )

    # ------------------------------------------------------------------
    def run(self, ctx: MeterContext) -> MeterResult:
        collected: List[ProviderUsage] = []
        degraded: List[str] = []
        for adapter in self.adapters:
            self._log.debug("fetching usage adapter=%s", adapter.name)
            try:
                usage = adapter.fetch_usage(ctx.window_start, ctx.window_end)
            except Exception as exc:  # noqa: BLE001 - per-adapter failure isolation
                self._log.warning("adapter %s failed: %s", adapter.name, exc)
                degraded.append(adapter.name)
                continue
            collected.extend(usage)
        ctx.raw_usage = collected

        status = MeterStatus.SUCCESS if not degraded else MeterStatus.DEGRADED
        notes = ""
        if degraded:
            notes = f"degraded adapters: {', '.join(sorted(degraded))}"
        return MeterResult(
            meter=self.name,
            status=status,
            duration_ms=0.0,
            items_in=len(self.adapters),
            items_out=len(collected),
            notes=notes,
        )

    # ------------------------------------------------------------------
    def adapter_summary(self) -> dict:
        """Helper used by `tokenmeter providers list`."""

        return {
            adapter.name: {
                "models": list(getattr(adapter, "pricing", {}).keys()),
                "class": adapter.__class__.__name__,
            }
            for adapter in self.adapters
        }
