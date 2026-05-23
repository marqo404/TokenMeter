"""Synthetic OpenAI adapter — deterministic gpt-4o + gpt-4o-mini usage."""

from __future__ import annotations

import random
from datetime import datetime, timedelta
from typing import List

from ..models import ProviderUsage
from .base import ProviderAdapter


class OpenAIAdapter(ProviderAdapter):
    name = "openai"
    pricing = {
        "gpt-4o": (5.0 / 1000, 15.0 / 1000),       # USD per 1M tokens (encoded /1k)
        "gpt-4o-mini": (0.15 / 1000, 0.60 / 1000),
    }

    def fetch_usage(self, start: datetime, end: datetime) -> List[ProviderUsage]:
        out: List[ProviderUsage] = []
        cursor = start.replace(hour=0, minute=0, second=0, microsecond=0)
        while cursor < end:
            rng = random.Random(self.seed(cursor))
            for model in ("gpt-4o", "gpt-4o-mini"):
                tokens_in = int(rng.randint(380_000, 920_000) * self.scale)
                tokens_out = int(rng.randint(180_000, 460_000) * self.scale)
                rate_in, rate_out = self.pricing[model]
                cost = round(tokens_in * rate_in / 1000 + tokens_out * rate_out / 1000, 4)
                out.append(
                    ProviderUsage(
                        provider=self.name,
                        model=model,
                        tokens_in=tokens_in,
                        tokens_out=tokens_out,
                        cost_usd=cost,
                        timestamp=cursor + timedelta(hours=12),
                        invoice_id=f"oai-{cursor.date().isoformat()}-{model}",
                        raw={"region": "us-east-1"},
                    )
                )
            cursor += timedelta(days=1)
        return out
