"""Print resume-to-job ranking quality on the synthetic fixtures (tests/fixtures/matching).
Usage: python -m app.scripts.eval_matching [--ranker legacy|context] [--rerank] [--json] [--model]
Without --model a deterministic concept embedder is used (validates the pipeline only); the keyword variant uses no embedder.
With --rerank (context ranker only) the top N is reranked: with --model by the real cross-encoder (RERANKER_MODEL), otherwise by a deterministic lexical stand-in.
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
def _print(results: dict, as_json: bool) -> None:  # type: ignore[type-arg]
    if as_json:
        print(json.dumps(results, indent=1))
        return
    for name, result in results.items():
        print(format_table(result, name))
        print()
def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ranker", choices=["legacy", "context"], default="legacy", help="legacy is the unchanged ranking; context is added by a later change")
    parser.add_argument("--rerank", action="store_true", help="context ranker only: blend a reranker into the top N")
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
    if args.rerank:
        if args.ranker != "context":
            raise SystemExit("--rerank needs --ranker context")
        from app.services.reranker import CrossEncoderReranker, LexicalOverlapReranker, context_rerank
        if args.model:
            from sentence_transformers import CrossEncoder
            reranker, reranker_name = CrossEncoderReranker(CrossEncoder(settings.reranker_model, max_length=256)), settings.reranker_model
        else:
            reranker, reranker_name = LexicalOverlapReranker(), "lexical stand-in (pipeline validation only)"
        label = f"context+rerank ({reranker_name})"
        results = {f"{label} keyword": evaluate_ranker(lambda resume, jobs: context_rerank(resume, jobs, reranker, None)), f"{label} hybrid ({embedder_name})": evaluate_ranker(lambda resume, jobs: context_rerank(resume, jobs, reranker, embedder))}
        _print(results, args.json)
        return
    variants = {f"{args.ranker} keyword": lambda resume, jobs: rank(resume, jobs, None), f"{args.ranker} hybrid ({embedder_name})": lambda resume, jobs: rank(resume, jobs, embedder)}
    results = {name: evaluate_ranker(ranker) for name, ranker in variants.items()}
    _print(results, args.json)
if __name__ == "__main__":
    main()
