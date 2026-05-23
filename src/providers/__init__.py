"""Provider adapter registry — MiMo is listed first as the flagship."""

from .anthropic import AnthropicAdapter
from .base import ProviderAdapter
from .google import GoogleAdapter
from .mimo import MiMoAdapter
from .openai import OpenAIAdapter
from .xai import XAIAdapter

ADAPTER_REGISTRY: dict[str, type[ProviderAdapter]] = {
    "mimo": MiMoAdapter,           # flagship — first
    "anthropic": AnthropicAdapter,
    "openai": OpenAIAdapter,
    "xai": XAIAdapter,
    "google": GoogleAdapter,
}


def build_default_adapters() -> list[ProviderAdapter]:
    """Return the canonical 5-adapter line-up with MiMo first."""

    return [cls() for cls in ADAPTER_REGISTRY.values()]


__all__ = [
    "ProviderAdapter",
    "MiMoAdapter",
    "AnthropicAdapter",
    "OpenAIAdapter",
    "XAIAdapter",
    "GoogleAdapter",
    "ADAPTER_REGISTRY",
    "build_default_adapters",
]
