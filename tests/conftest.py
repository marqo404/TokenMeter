"""Shared pytest fixtures for the TokenMeter test suite."""

from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import List

import pytest

# Ensure the project root is on sys.path so `import src.*` works under pytest.
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.director import MeterDirector
from src.models import (
    Alert,
    AlertSeverity,
    BillingPoint,
    Budget,
    BudgetPeriod,
    MeterContext,
    ProviderUsage,
)
from src.storage import SqliteDB


# ---------------------------------------------------------------------------
# datetime helpers


@pytest.fixture
def fixed_now() -> datetime:
    """Deterministic UTC anchor used across the suite."""

    return datetime(2025, 5, 20, 12, 0, 0, tzinfo=timezone.utc)


@pytest.fixture
def window_7d(fixed_now):
    return fixed_now - timedelta(days=7), fixed_now


# ---------------------------------------------------------------------------
# storage


@pytest.fixture
def tmp_db():
    db = SqliteDB(":memory:")
    try:
        yield db
    finally:
        db.close()


# ---------------------------------------------------------------------------
# director


@pytest.fixture
def director_factory():
    """Yields a callable returning a fresh MeterDirector. Cleans up after."""

    created: list[MeterDirector] = []

    def _make(**kwargs) -> MeterDirector:
        d = MeterDirector(db_path=":memory:", **kwargs)
        created.append(d)
        return d

    try:
        yield _make
    finally:
        for d in created:
            try:
                d.close()
            except Exception:
                pass


# ---------------------------------------------------------------------------
# sample data


@pytest.fixture
def sample_usage(fixed_now) -> List[ProviderUsage]:
    base = fixed_now - timedelta(days=2)
    return [
        ProviderUsage(
            provider="mimo",
            model="mimo-v2.5-pro",
            tokens_in=1_000_000,
            tokens_out=500_000,
            cost_usd=42.5,
            timestamp=base,
            invoice_id="mimo-2025-05-18-v25",
            reasoning_tokens=200_000,
            agent_session_id="agent-001",
            raw={"tier": "team"},
        ),
        ProviderUsage(
            provider="mimo",
            model="mimo-flash",
            tokens_in=400_000,
            tokens_out=120_000,
            cost_usd=4.2,
            timestamp=base + timedelta(hours=4),
            invoice_id="mimo-2025-05-18-flash",
            reasoning_tokens=10_000,
            agent_session_id="agent-002",
        ),
        ProviderUsage(
            provider="openai",
            model="gpt-4o",
            tokens_in=600_000,
            tokens_out=200_000,
            cost_usd=18.7,
            timestamp=base + timedelta(hours=1),
            invoice_id="oai-2025-05-18-gpt4o",
        ),
        ProviderUsage(
            provider="openai",
            model="gpt-4o-mini",
            tokens_in=200_000,
            tokens_out=80_000,
            cost_usd=0.85,
            timestamp=base + timedelta(hours=2),
            invoice_id="oai-2025-05-18-mini",
        ),
        ProviderUsage(
            provider="anthropic",
            model="claude-sonnet-4",
            tokens_in=320_000,
            tokens_out=140_000,
            cost_usd=12.4,
            timestamp=base + timedelta(hours=5),
            invoice_id="anth-2025-05-18-sonnet",
        ),
    ]


@pytest.fixture
def sample_points(fixed_now) -> List[BillingPoint]:
    base = fixed_now - timedelta(days=4)
    spec = [
        ("mimo", "mimo-v2.5-pro", 900_000, 410_000, 38.0, 220_000, "agent-A"),
        ("mimo", "mimo-100t", 700_000, 320_000, 22.0, 90_000, "agent-A"),
        ("mimo", "mimo-flash", 250_000, 110_000, 3.5, 8_000, "agent-B"),
        ("openai", "gpt-4o", 540_000, 210_000, 17.4, 0, None),
        ("openai", "gpt-4o-mini", 180_000, 90_000, 0.55, 0, None),
        ("anthropic", "claude-sonnet-4", 300_000, 130_000, 11.2, 0, None),
        ("anthropic", "claude-opus-4", 110_000, 60_000, 14.5, 0, None),
        ("xai", "grok-4", 95_000, 42_000, 1.85, 0, None),
        ("google", "gemini-2.5-pro", 220_000, 105_000, 1.4, 0, None),
    ]
    out: List[BillingPoint] = []
    for i, row in enumerate(spec):
        provider, model, ti, to, cost, reason, session = row
        out.append(
            BillingPoint(
                provider=provider,
                model=model,
                tokens_in=ti,
                tokens_out=to,
                cost_usd=cost,
                timestamp=base + timedelta(hours=i * 3),
                invoice_id=f"inv-{i:02d}-{provider}-{model}",
                reasoning_tokens=reason,
                agent_session_id=session,
            )
        )
    return out


@pytest.fixture
def sample_alerts(fixed_now) -> List[Alert]:
    return [
        Alert(
            rule="mimo.hard_cap",
            provider="mimo",
            severity=AlertSeverity.INFO,
            message="info ping",
            triggered_at=fixed_now,
            current_value=120.0,
            threshold=2000.0,
            extra={"kind": "hard_cap"},
        ),
        Alert(
            rule="openai.daily_cap",
            provider="openai",
            severity=AlertSeverity.WARN,
            message="approaching daily cap",
            triggered_at=fixed_now,
            current_value=85.0,
            threshold=100.0,
            extra={"kind": "daily_cap"},
        ),
        Alert(
            rule="global.hard_cap",
            provider="global",
            severity=AlertSeverity.CRITICAL,
            message="over global cap",
            triggered_at=fixed_now,
            current_value=6000.0,
            threshold=5000.0,
            extra={"kind": "hard_cap"},
        ),
    ]


@pytest.fixture
def sample_budget() -> Budget:
    return Budget(
        provider="mimo",
        period=BudgetPeriod.MONTHLY,
        hard_cap_usd=2000.0,
        daily_cap_usd=120.0,
        percent_of_total=60.0,
        label="MiMo flagship",
    )


@pytest.fixture
def sample_ctx(fixed_now, sample_points, sample_usage) -> MeterContext:
    ctx = MeterContext(
        window_start=fixed_now - timedelta(days=7),
        window_end=fixed_now,
    )
    ctx.raw_usage = list(sample_usage)
    ctx.invoices = list(sample_usage)
    ctx.normalized_points = list(sample_points)
    return ctx
