"""BillingFetcherMeter — pulls invoices, dedupes by invoice_id.

In the synthetic adapters every ProviderUsage already carries a unique
`invoice_id`. The fetcher's job is to make that contract explicit:
producing a deduped invoice list, regardless of how the adapters were
shimmed (some real providers double-emit on retry).
"""

from __future__ import annotations

from typing import Dict, List, Optional

from ..models import MeterContext, MeterResult, MeterStatus, ProviderUsage
from .base import Meter, MeterMeta


class BillingFetcherMeter(Meter):
    """Second meter — turns raw_usage into deduplicated invoices."""

    name = "billing_fetcher"

    def __init__(self, *, config: Optional[dict] = None) -> None:
        super().__init__(config=config)
        self.rate_limited_providers: set[str] = set(
            (config or {}).get("rate_limited", [])
        )

    @property
    def meta(self) -> MeterMeta:
        return MeterMeta(
            name=self.name,
            description="Dedupe ProviderUsage records by invoice_id and surface rate-limited stubs.",
            consumes=("ctx.raw_usage",),
            produces=("ctx.invoices",),
        )

    # ------------------------------------------------------------------
    def run(self, ctx: MeterContext) -> MeterResult:
        seen: Dict[str, ProviderUsage] = {}
        duplicates = 0
        rate_limited_dropped = 0
        for usage in ctx.raw_usage:
            key = self._dedupe_key(usage)
            if usage.provider in self.rate_limited_providers:
                # mimic a stub being silently skipped under rate limit
                rate_limited_dropped += 1
                continue
            existing = seen.get(key)
            if existing is None:
                seen[key] = usage
                continue
            duplicates += 1
            # keep the higher-cost copy as the canonical invoice
            if usage.cost_usd > existing.cost_usd:
                seen[key] = usage
        invoices = sorted(
            seen.values(), key=lambda u: (u.timestamp, u.provider, u.model)
        )
        ctx.invoices = invoices

        notes_parts: List[str] = []
        if duplicates:
            notes_parts.append(f"deduped={duplicates}")
        if rate_limited_dropped:
            notes_parts.append(f"rate_limited_dropped={rate_limited_dropped}")
        notes = ", ".join(notes_parts)

        status = MeterStatus.SUCCESS
        if not invoices:
            status = MeterStatus.DEGRADED
            notes = (notes + "; no invoices produced").strip("; ")

        return MeterResult(
            meter=self.name,
            status=status,
            duration_ms=0.0,
            items_in=len(ctx.raw_usage),
            items_out=len(invoices),
            notes=notes,
        )

    # ------------------------------------------------------------------
    @staticmethod
    def _dedupe_key(usage: ProviderUsage) -> str:
        return f"{usage.invoice_id}|{usage.provider}|{usage.model}|{usage.timestamp.isoformat()}"

    # convenience for tests + diagnostics
    def stats(self, ctx: MeterContext) -> dict:
        return {
            "raw": len(ctx.raw_usage),
            "invoices": len(ctx.invoices),
            "rate_limited": sorted(self.rate_limited_providers),
        }
