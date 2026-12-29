"""Embedder for search. Optional: returns None when sentence-transformers is not installed (keyword-only search)."""
from __future__ import annotations
from functools import lru_cache
from app.ai.embeddings import SentenceTransformerEmbeddings
from app.core.config import settings
@lru_cache(maxsize=1)
def _load() -> SentenceTransformerEmbeddings | None:
    try:
        import sentence_transformers  # noqa: F401
    except Exception:  # an import failure is the normal "not installed" case, not an error
        return None
    return SentenceTransformerEmbeddings(settings.ai_embedding_model)
def get_search_embedder() -> SentenceTransformerEmbeddings | None:
    """Ignores match_use_embeddings (that flag only gates the matching module)."""
    return _load() if settings.search_hybrid_enabled else None
