"""Tests for src.providers — adapters + base."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from src.providers import (
    ADAPTER_REGISTRY,
    AnthropicAdapter,
    GoogleAdapter,
    MiMoAdapter,
    OpenAIAdapter,
    XAIAdapter,
    build_default_adapters,
)


def _window():
    end = datetime(2025, 5, 20, tzinfo=timezone.utc)
    return end - timedelta(days=3), end


# -- registry ---------------------------------------------------------------


def test_build_default_adapters_returns_five_adapters():
    adapters = build_default_adapters()
    assert len(adapters) == 5
    names = [a.name for a in adapters]
    assert names[0] == "mimo"  # flagship listed first
    assert set(names) == {"mimo", "openai", "anthropic", "xai", "google"}


def test_adapter_registry_keyed_by_name():
    assert set(ADAPTER_REGISTRY.keys()) == {"mimo", "openai", "anthropic", "xai", "google"}


# -- per-adapter happy paths ------------------------------------------------


def test_openai_adapter_returns_records():
    s, e = _window()
    out = OpenAIAdapter().fetch_usage(s, e)
    assert len(out) > 0
    assert all(u.provider == "openai" for u in out)
    assert all(u.cost_usd > 0 for u in out)


def test_anthropic_adapter_returns_records():
    s, e = _window()
    out = AnthropicAdapter().fetch_usage(s, e)
    assert len(out) > 0
    assert all(u.provider == "anthropic" for u in out)


def test_xai_adapter_returns_records():
    s, e = _window()
    out = XAIAdapter().fetch_usage(s, e)
    assert len(out) > 0
    assert all(u.provider == "xai" for u in out)


def test_google_adapter_returns_records():
    s, e = _window()
    out = GoogleAdapter().fetch_usage(s, e)
    assert len(out) > 0
    assert all(u.provider == "google" for u in out)


def test_mimo_adapter_populates_agent_session_id():
    s, e = _window()
    out = MiMoAdapter().fetch_usage(s, e)
    assert len(out) > 0
    assert all(u.agent_session_id and u.agent_session_id.startswith("agent-") for u in out)
    # three model variants per day
    models = {u.model for u in out}
    assert models == {"mimo-v2.5-pro", "mimo-100t", "mimo-flash"}


def test_non_mimo_adapters_have_no_agent_session_id():
    s, e = _window()
    for cls in (OpenAIAdapter, AnthropicAdapter, XAIAdapter, GoogleAdapter):
        for u in cls().fetch_usage(s, e):
            assert not u.agent_session_id


def test_mimo_batch_discount_brackets():
    # below first bracket -> 0 discount
    assert MiMoAdapter._batch_discount(100) == 0.0
    # crosses 5M tier
    assert MiMoAdapter._batch_discount(6_000_000) == 0.06
    # crosses 50M tier (max)
    assert MiMoAdapter._batch_discount(60_000_000) == 0.18
    # all returns are between 0 and 1
    for tokens in (0, 1_000, 5_000_000, 50_000_000):
        d = MiMoAdapter._batch_discount(tokens)
        assert 0.0 <= d < 1.0


def test_adapter_seed_is_deterministic():
    s, _ = _window()
    a = OpenAIAdapter()
    assert a.seed(s) == a.seed(s)
    # different days produce different seeds
    assert a.seed(s) != a.seed(s + timedelta(days=1))


def test_adapter_cost_returns_positive_float():
    a = OpenAIAdapter()
    cost = a.cost("gpt-4o", 100_000, 50_000)
    assert isinstance(cost, float)
    assert cost > 0


def test_adapter_cost_unknown_model_returns_zero():
    a = OpenAIAdapter()
    assert a.cost("unknown-model", 100, 50) == 0.0


def test_adapters_deterministic_across_calls():
    s, e = _window()
    a, b = OpenAIAdapter().fetch_usage(s, e), OpenAIAdapter().fetch_usage(s, e)
    assert len(a) == len(b)
    for u1, u2 in zip(a, b):
        assert u1.tokens_in == u2.tokens_in
        assert u1.cost_usd == u2.cost_usd
        assert u1.invoice_id == u2.invoice_id
