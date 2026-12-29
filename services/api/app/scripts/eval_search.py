"""Print the keyword-only vs hybrid relevance table on the synthetic fixtures.

Usage: python -m app.scripts.eval_search [--model]
Without --model a deterministic concept embedder is used (validates the pipeline only).
With --model the configured sentence-transformers model (AI_EMBEDDING_MODEL) is used; it needs requirements-ai.txt.
"""
from __future__ import annotations

import argparse

from app.core.config import settings
from app.services.search_eval import ConceptEmbedder, evaluate, format_table


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", action="store_true", help="use the real sentence-transformers model instead of the concept embedder")
    args = parser.parse_args()
    if args.model:
        from app.ai.embeddings import SentenceTransformerEmbeddings

        embedder, name = SentenceTransformerEmbeddings(settings.ai_embedding_model), settings.ai_embedding_model
    else:
        embedder, name = ConceptEmbedder(), "concept embedder (deterministic, pipeline validation only)"
    print(format_table(evaluate(embedder), name))


if __name__ == "__main__":
    main()
