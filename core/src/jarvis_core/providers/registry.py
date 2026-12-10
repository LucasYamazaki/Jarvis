from __future__ import annotations

from ..config import Settings
from ..secret_store import get_secret
from .base import LLMProvider
from .gemini import GeminiProvider
from .mock import MockProvider
from .ollama import OllamaProvider


def build_provider(settings: Settings, name: str | None = None) -> LLMProvider:
    name = name or settings.provider
    if name == "ollama":
        return OllamaProvider(
            settings.ollama_url, settings.ollama_model, settings.provider_timeout_s
        )
    if name == "gemini":
        return GeminiProvider(
            get_secret("gemini_api_key"), settings.gemini_model, settings.provider_timeout_s
        )
    if name == "mock":
        return MockProvider()
    raise ValueError(f"Provedor desconhecido: {name}")
