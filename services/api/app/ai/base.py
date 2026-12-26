from __future__ import annotations

from typing import Any, Protocol


class AIProviderError(Exception):
    """Raised by providers for any failure (network, timeout, bad response)."""


class LLMProvider(Protocol):
    name: str

    def complete_json(self, prompt: str, schema: dict[str, Any]) -> dict[str, Any]: ...


class EmbeddingProvider(Protocol):
    def embed(self, texts: list[str]) -> list[list[float]]: ...
