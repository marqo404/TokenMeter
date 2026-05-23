"""NormalizerMeter — unifies provider-specific schemas into BillingPoint.

ProviderUsage is permissive: MiMo carries reasoning_tokens, batch_discount,
agent_session_id; OpenAI/Anthropic/etc carry simpler shapes. Downstream
meters need a single typed record. This meter:

  * drops zero-cost rows
  * coerces optional fields with safe defaults
  * sorts by timestamp so the timeseries store writes in order
  * preserves MiMo's reasoning + session signal end-to-end
"""

from __future__ import annotations

from typing import List, Optional

from ..models import BillingPoint, MeterContext, MeterResult, MeterStatus, ProviderUsage
from .base import Meter, MeterMeta


class NormalizerMeter(Meter):
    """Third meter — produces normalized_points from invoices."""

    name = "normalizer"

    def __init__(self, *, config: Optional[dict] = None) -> None:
        super().__init__(config=config)
        self.drop_zero_cost: bool = (config or {}).get("drop_zero_cost", True)

    @property
    def meta(self) -> MeterMeta:
        return MeterMeta(
            name=self.name,
            description="Normalize ProviderUsage into BillingPoint records.",
            consumes=("ctx.invoices",),
            produces=("ctx.normalized_points",),
        )

    # ------------------------------------------------------------------
    def run(self, ctx: MeterContext) -> MeterResult:
        source: List[ProviderUsage] = ctx.invoices or ctx.raw_usage
        points: List[BillingPoint] = []
        dropped_zero = 0
        coerced = 0
        for usage in source:
            if self.drop_zero_cost and usage.cost_usd <= 0:
                dropped_zero += 1
                continue
            tokens_in = max(int(usage.tokens_in or 0), 0)
            tokens_out = max(int(usage.tokens_out or 0), 0)
            reasoning = max(int(usage.reasoning_tokens or 0), 0)
            if tokens_in == 0 and tokens_out == 0 and reasoning > 0:
                # MiMo edge: pure reasoning batch; flatten to tokens_out for OLAP
                tokens_out = reasoning
                coerced += 1
            point = BillingPoint(
                provider=usage.provider,
                model=usage.model,
                tokens_in=tokens_in,
                tokens_out=tokens_out,
                cost_usd=round(float(usage.cost_usd or 0.0), 6),
                timestamp=usage.timestamp,
                invoice_id=usage.invoice_id,
                reasoning_tokens=reasoning,
                agent_session_id=usage.agent_session_id,
            )
            points.append(point)
        points.sort(key=lambda p: (p.timestamp, p.provider, p.model))
        ctx.normalized_points = points

        status = MeterStatus.SUCCESS if points else MeterStatus.DEGRADED
        note_bits: List[str] = []
        if dropped_zero:
            note_bits.append(f"dropped_zero_cost={dropped_zero}")
        if coerced:
            note_bits.append(f"coerced_reasoning_only={coerced}")
        return MeterResult(
            meter=self.name,
            status=status,
            duration_ms=0.0,
            items_in=len(source),
            items_out=len(points),
            notes=", ".join(note_bits),
        )

    # ------------------------------------------------------------------
    def per_model_breakdown(self, ctx: MeterContext) -> dict:
        """Diagnostic helper — model-level aggregates from normalized points."""

        out: dict[str, dict] = {}
        for p in ctx.normalized_points:
            key = f"{p.provider}::{p.model}"
            bucket = out.setdefault(
                key,
                {"provider": p.provider, "model": p.model, "cost_usd": 0.0, "tokens": 0},
            )
            bucket["cost_usd"] += p.cost_usd
            bucket["tokens"] += p.total_tokens()
        return out
