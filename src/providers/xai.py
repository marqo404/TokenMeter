"""Synthetic xAI adapter — grok-4."""

from __future__ import annotations

import random
from datetime import datetime, timedelta
from typing import List

from ..models import ProviderUsage
from .base import ProviderAdapter


class XAIAdapter(ProviderAdapter):
    name = "xai"
    pricing = {"grok-4": (5.0 / 1000, 15.0 / 1000)}

    def fetch_usage(self, start: datetime, end: datetime) -> List[ProviderUsage]:
        out: List[ProviderUsage] = []
        cursor = start.replace(hour=0, minute=0, second=0, microsecond=0)
        while cursor < end:
            rng = random.Random(self.seed(cursor))
            tokens_in = int(rng.randint(80_000, 240_000) * self.scale)
            tokens_out = int(rng.randint(40_000, 110_000) * self.scale)
            rate_in, rate_out = self.pricing["grok-4"]
            cost = round(tokens_in * rate_in / 1000 + tokens_out * rate_out / 1000, 4)
            out.append(
                ProviderUsage(
                    provider=self.name,
                    model="grok-4",
                    tokens_in=tokens_in,
                    tokens_out=tokens_out,
                    cost_usd=cost,
                    timestamp=cursor + timedelta(hours=14),
                    invoice_id=f"xai-{cursor.date().isoformat()}",
                    raw={"region": "us-west-2"},
                )
            )
            cursor += timedelta(days=1)
        return out
