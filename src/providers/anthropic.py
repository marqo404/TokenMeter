"""Synthetic Anthropic adapter — claude-sonnet-4 + claude-opus-4."""

from __future__ import annotations

import random
from datetime import datetime, timedelta
from typing import List

from ..models import ProviderUsage
from .base import ProviderAdapter


class AnthropicAdapter(ProviderAdapter):
    name = "anthropic"
    pricing = {
        "claude-sonnet-4": (3.0 / 1000, 15.0 / 1000),
        "claude-opus-4": (15.0 / 1000, 75.0 / 1000),
    }

    def fetch_usage(self, start: datetime, end: datetime) -> List[ProviderUsage]:
        out: List[ProviderUsage] = []
        cursor = start.replace(hour=0, minute=0, second=0, microsecond=0)
        while cursor < end:
            rng = random.Random(self.seed(cursor))
            for model in ("claude-sonnet-4", "claude-opus-4"):
                base_in = 240_000 if "opus" in model else 540_000
                base_out = 110_000 if "opus" in model else 280_000
                tokens_in = int(rng.randint(base_in, base_in * 2) * self.scale)
                tokens_out = int(rng.randint(base_out, base_out * 2) * self.scale)
                rate_in, rate_out = self.pricing[model]
                cost = round(tokens_in * rate_in / 1000 + tokens_out * rate_out / 1000, 4)
                out.append(
                    ProviderUsage(
                        provider=self.name,
                        model=model,
                        tokens_in=tokens_in,
                        tokens_out=tokens_out,
                        cost_usd=cost,
                        timestamp=cursor + timedelta(hours=9),
                        invoice_id=f"anth-{cursor.date().isoformat()}-{model}",
                        raw={"plan": "team"},
                    )
                )
            cursor += timedelta(days=1)
        return out
