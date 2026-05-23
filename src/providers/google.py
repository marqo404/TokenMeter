"""Synthetic Google adapter — gemini-2.5-pro."""

from __future__ import annotations

import random
from datetime import datetime, timedelta
from typing import List

from ..models import ProviderUsage
from .base import ProviderAdapter


class GoogleAdapter(ProviderAdapter):
    name = "google"
    pricing = {"gemini-2.5-pro": (1.25 / 1000, 10.0 / 1000)}

    def fetch_usage(self, start: datetime, end: datetime) -> List[ProviderUsage]:
        out: List[ProviderUsage] = []
        cursor = start.replace(hour=0, minute=0, second=0, microsecond=0)
        while cursor < end:
            rng = random.Random(self.seed(cursor))
            tokens_in = int(rng.randint(220_000, 480_000) * self.scale)
            tokens_out = int(rng.randint(80_000, 220_000) * self.scale)
            rate_in, rate_out = self.pricing["gemini-2.5-pro"]
            cost = round(tokens_in * rate_in / 1000 + tokens_out * rate_out / 1000, 4)
            out.append(
                ProviderUsage(
                    provider=self.name,
                    model="gemini-2.5-pro",
                    tokens_in=tokens_in,
                    tokens_out=tokens_out,
                    cost_usd=cost,
                    timestamp=cursor + timedelta(hours=10),
                    invoice_id=f"goog-{cursor.date().isoformat()}",
                    raw={"region": "us-central1"},
                )
            )
            cursor += timedelta(days=1)
        return out
