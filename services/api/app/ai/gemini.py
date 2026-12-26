from __future__ import annotations

import json
from typing import Any

import httpx

from app.ai.base import AIProviderError
from app.ai.redact import redact_text

GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"


class GeminiProvider:
    name = "gemini"

    def __init__(self, api_key: str, model: str, timeout: float, transport: httpx.BaseTransport | None = None) -> None:
        self.api_key = api_key
        self.model = model
        self.timeout = timeout
        self.transport = transport

    def complete_json(self, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        # The caller already redacts; redacting again is idempotent and keeps this provider safe on its own.
        body = {
            "contents": [{"role": "user", "parts": [{"text": redact_text(prompt)}]}],
            "generationConfig": {"temperature": 0, "responseMimeType": "application/json"},
        }
        try:
            with httpx.Client(timeout=self.timeout, transport=self.transport) as client:
                response = client.post(
                    f"{GEMINI_BASE_URL}/models/{self.model}:generateContent",
                    json=body,
                    headers={"x-goog-api-key": self.api_key},
                )
                response.raise_for_status()
            result = json.loads(response.json()["candidates"][0]["content"]["parts"][0]["text"])
        except Exception as exc:
            raise AIProviderError(type(exc).__name__) from None
        if not isinstance(result, dict):
            raise AIProviderError("NotAnObject")
        return result
