"""Print resume-to-job ranking quality on the synthetic fixtures (tests/fixtures/matching).
Usage: python -m app.scripts.eval_matching [--ranker legacy|context] [--json] [--model]
Without --model a deterministic concept embedder is used (validates the pipeline only); the keyword variant uses no embedder.
With --model the configured sentence-transformers model (AI_EMBEDDING_MODEL) is used; it needs requirements-ai.txt.
"""
from __future__ import annotations
import argparse
import json
from app.core.config import settings
from app.services.legacy_ranker import legacy_rank
from app.services.matching_eval import evaluate_ranker, format_table
from app.services.search_eval import ConceptEmbedder
def _embedder(model: bool):  # type: ignore[no-untyped-def]
    if model:
        from app.ai.embeddings import SentenceTransformerEmbeddings
        return SentenceTransformerEmbeddings(settings.ai_embedding_model), settings.ai_embedding_model
    return ConceptEmbedder(), "concept embedder (deterministic, pipeline validation only)"
def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ranker", choices=["legacy", "context"], default="legacy", help="legacy is the unchanged ranking; context is added by a later change")
    parser.add_argument("--json", action="store_true", help="print machine readable results")
    parser.add_argument("--model", action="store_true", help="use the real sentence-transformers model for the hybrid variant")
    args = parser.parse_args()
    if args.ranker == "context":
        try:
            from app.services.context_ranker import context_rank as rank  # type: ignore[import-not-found]
        except ImportError:
            raise SystemExit("the context ranker is not implemented yet") from None
    else:
        rank = legacy_rank
    embedder, embedder_name = _embedder(args.model)
    variants = {f"{args.ranker} keyword": lambda resume, jobs: rank(resume, jobs, None), f"{args.ranker} hybrid ({embedder_name})": lambda resume, jobs: rank(resume, jobs, embedder)}
    results = {name: evaluate_ranker(ranker) for name, ranker in variants.items()}
    if args.json:
        print(json.dumps(results, indent=1))
        return
    for name, result in results.items():
        print(format_table(result, name))
        print()
if __name__ == "__main__":
    main()
