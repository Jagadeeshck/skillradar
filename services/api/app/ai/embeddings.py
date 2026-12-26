from __future__ import annotations

import hashlib
import math

from app.ai.base import AIProviderError


class SentenceTransformerEmbeddings:
    """Optional extra (requirements-ai.txt). The model is imported and loaded lazily."""

    def __init__(self, model_name: str) -> None:
        self.model_name = model_name
        self._model = None

    def embed(self, texts: list[str]) -> list[list[float]]:
        if self._model is None:
            try:
                from sentence_transformers import SentenceTransformer
            except ImportError as exc:
                raise AIProviderError("sentence-transformers is not installed (see requirements-ai.txt)") from exc
            self._model = SentenceTransformer(self.model_name)
        return [list(map(float, row)) for row in self._model.encode(texts, normalize_embeddings=True)]


class HashingFakeEmbeddings:
    """Deterministic offline embeddings for tests."""

    def __init__(self, dim: int = 32) -> None:
        self.dim = dim
        self.inputs: list[str] = []

    def embed(self, texts: list[str]) -> list[list[float]]:
        self.inputs.extend(texts)
        vectors = []
        for text in texts:
            vec = [0.0] * self.dim
            for token in text.lower().split():
                vec[int(hashlib.sha256(token.encode()).hexdigest(), 16) % self.dim] += 1.0
            norm = math.sqrt(sum(v * v for v in vec)) or 1.0
            vectors.append([v / norm for v in vec])
        return vectors


def build_embedding_text(skills: list[str], titles: list[str], seniority: str | None) -> str:
    """Only skills, titles and seniority are embedded, never raw resume text."""
    parts = [*skills, *titles]
    if seniority:
        parts.append(seniority)
    return ", ".join(parts)
