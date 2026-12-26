from __future__ import annotations

import json
from typing import Any

import httpx

from app.ai.base import AIProviderError


class OllamaProvider:
    name = "ollama"

    def __init__(self, base_url: str, model: str, timeout: float, transport: httpx.BaseTransport | None = None) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout
        self.transport = transport

    def complete_json(self, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        body = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "format": schema,
            "stream": False,
            "options": {"temperature": 0},
        }
        try:
            with httpx.Client(timeout=self.timeout, transport=self.transport) as client:
                response = client.post(f"{self.base_url}/api/chat", json=body)
                response.raise_for_status()
            result = json.loads(response.json()["message"]["content"])
        except Exception as exc:  # network, status, shape and JSON errors all degrade the same way
            raise AIProviderError(type(exc).__name__) from None
        if not isinstance(result, dict):
            raise AIProviderError("NotAnObject")
        return result
