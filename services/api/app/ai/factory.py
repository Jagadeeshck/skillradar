from __future__ import annotations

from app.ai.base import LLMProvider
from app.ai.gemini import GeminiProvider
from app.ai.ollama import OllamaProvider
from app.core.config import settings


def get_llm_provider() -> LLMProvider | None:
    if settings.ai_llm_provider == "ollama":
        return OllamaProvider(settings.ollama_base_url, settings.ollama_model, settings.ai_timeout_seconds)
    return None


def get_fallback_provider() -> LLMProvider | None:
    if settings.ai_fallback_provider == "gemini" and settings.gemini_api_key:
        return GeminiProvider(settings.gemini_api_key, settings.gemini_model, settings.ai_timeout_seconds)
    return None
