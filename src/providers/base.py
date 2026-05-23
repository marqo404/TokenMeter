"""Provider adapter base class — sync, deterministic, synthetic."""

from __future__ import annotations

import hashlib
from abc import ABC, abstractmethod
from datetime import datetime
from typing import List

from ..models import ProviderUsage


class ProviderAdapter(ABC):
    """Sync provider adapter. fetch_usage returns ProviderUsage records.

    Subclasses must set `name` and implement `fetch_usage`. The base class
    provides a deterministic seed helper so synthetic data stays reproducible
    across runs given the same window.
    """

    name: str = "base"
    pricing: dict[str, tuple[float, float]] = {}

    def __init__(self, api_key: str = "synthetic", *, scale: float = 1.0) -> None:
        self.api_key = api_key
        self.scale = float(scale)

    # ------------------------------------------------------------------
    @abstractmethod
    def fetch_usage(self, start: datetime, end: datetime) -> List[ProviderUsage]:
        """Return synthetic usage points for the window."""

    # ------------------------------------------------------------------
    def seed(self, day: datetime) -> int:
        """Deterministic per-day seed derived from name + ISO date."""

        material = f"{self.name}|{day.date().isoformat()}".encode()
        return int(hashlib.sha256(material).hexdigest()[:8], 16)

    def cost(self, model: str, tokens_in: int, tokens_out: int) -> float:
        """Compute USD cost from tokens using `pricing` (per-1k token rates)."""

        rate_in, rate_out = self.pricing.get(model, (0.0, 0.0))
        return round(
            (tokens_in / 1000.0) * rate_in + (tokens_out / 1000.0) * rate_out, 6
        )

    def __repr__(self) -> str:  # pragma: no cover - cosmetic
        return f"<{self.__class__.__name__} name={self.name!r} scale={self.scale}>"
