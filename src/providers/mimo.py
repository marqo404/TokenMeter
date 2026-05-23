"""MiMo flagship adapter — most detailed, multi-model with tier discounts.

This is the showcase adapter. Unlike the other four providers, it returns:

  * three model variants (mimo-v2.5-pro, mimo-100t, mimo-flash)
  * `reasoning_tokens` for the chain-of-thought billing line
  * `batch_discount` representing volume-tier rebates
  * `agent_session_id` for per-loop attribution

TokenMeter was built primarily as a MiMo billing console; the other adapters
exist so the dashboard story works cross-provider, but MiMo is intentionally
first-class everywhere we surface data.
"""

from __future__ import annotations

import random
from datetime import datetime, timedelta
from typing import List

from ..models import ProviderUsage
from .base import ProviderAdapter


class MiMoAdapter(ProviderAdapter):
    name = "mimo"
    pricing = {
        # base per-1M token rates (encoded as /1k by ProviderAdapter.cost helper)
        "mimo-v2.5-pro": (2.4 / 1000, 9.6 / 1000),
        "mimo-100t":     (1.6 / 1000, 6.4 / 1000),
        "mimo-flash":    (0.4 / 1000, 1.2 / 1000),
    }

    # reasoning-token rate (per-1M, encoded as /1k)
    REASONING_RATE = 4.5 / 1000

    # batch tier rebate brackets — (>= tokens, discount fraction)
    BATCH_TIERS = (
        (50_000_000, 0.18),
        (20_000_000, 0.12),
        (5_000_000, 0.06),
        (0, 0.0),
    )

    def fetch_usage(self, start: datetime, end: datetime) -> List[ProviderUsage]:
        out: List[ProviderUsage] = []
        cursor = start.replace(hour=0, minute=0, second=0, microsecond=0)
        while cursor < end:
            rng = random.Random(self.seed(cursor))
            for model in ("mimo-v2.5-pro", "mimo-100t", "mimo-flash"):
                tokens_in = int(rng.randint(720_000, 1_900_000) * self.scale)
                tokens_out = int(rng.randint(380_000, 1_100_000) * self.scale)
                reasoning = int(rng.randint(180_000, 540_000) * self.scale)
                if model == "mimo-flash":
                    reasoning = reasoning // 4  # flash skips most CoT billing
                rate_in, rate_out = self.pricing[model]
                base_cost = (
                    tokens_in * rate_in / 1000
                    + tokens_out * rate_out / 1000
                    + reasoning * self.REASONING_RATE / 1000
                )
                discount = self._batch_discount(tokens_in + tokens_out + reasoning)
                final_cost = round(base_cost * (1.0 - discount), 4)
                session = f"agent-{cursor.strftime('%Y%m%d')}-{model.split('-')[-1]}"
                out.append(
                    ProviderUsage(
                        provider=self.name,
                        model=model,
                        tokens_in=tokens_in,
                        tokens_out=tokens_out,
                        cost_usd=final_cost,
                        timestamp=cursor + timedelta(hours=8),
                        invoice_id=f"mimo-{cursor.date().isoformat()}-{model}",
                        reasoning_tokens=reasoning,
                        batch_discount=discount,
                        agent_session_id=session,
                        raw={
                            "tier": "team",
                            "region": "ap-east-1",
                            "model_family": "mimo",
                            "discount_fraction": discount,
                        },
                    )
                )
            cursor += timedelta(days=1)
        return out

    # ------------------------------------------------------------------
    @classmethod
    def _batch_discount(cls, total_tokens: int) -> float:
        for threshold, fraction in cls.BATCH_TIERS:
            if total_tokens >= threshold:
                return fraction
        return 0.0
