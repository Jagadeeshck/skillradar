"""Offline relevance evaluation: keyword-only (pure-Python BM25) vs hybrid (BM25 + cosine over embeddings + RRF).

Metrics are nDCG@10 and recall@10 on the synthetic fixtures in tests/fixtures/relevance. The embedder is pluggable.
ConceptEmbedder is deterministic and only validates the pipeline; it is not evidence of real-model quality.
"""
from __future__ import annotations

import json
import math
import re
from collections import Counter
from pathlib import Path
from typing import Any, Protocol

from app.services.hybrid_search import parse_query, rrf_fuse

FIXTURE_DIR = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "relevance"
K = 10
WINDOW = 100
_TOKEN = re.compile(r"[a-z0-9+#]+")


class Embedder(Protocol):
    def embed(self, texts: list[str]) -> list[list[float]]: ...


CONCEPT_TERMS: dict[str, tuple[str, ...]] = {
    "infra": ("reliability", "sre", "devops", "kubernetes", "k8s", "helm", "container", "orchestration", "terraform", "infrastructure", "cloud", "platform", "deployments", "release", "uptime", "on-call", "slo", "docker"),
    "backend": ("backend", "api", "apis", "microservices", "rest", "server-side", "server", "spring", "java", "services", "transaction"),
    "data": ("pipelines", "pipeline", "etl", "spark", "airflow", "warehouse", "streaming", "kafka", "lakehouse", "databricks", "dbt", "ingestion", "batch"),
    "ml": ("machine", "learning", "model", "models", "llm", "language", "nlp", "neural", "mlops", "scientist", "embeddings", "retrieval augmented"),
    "frontend": ("frontend", "ui", "interface", "interfaces", "css", "react", "components", "web", "accessible", "next.js", "typescript"),
    "search": ("search", "ranking", "relevance", "elasticsearch", "opensearch", "retrieval", "query", "indexing", "observability"),
    "security": ("security", "attackers", "threat", "threats", "pentest", "pentests", "penetration", "soc", "iam", "protect", "hardening", "secrets"),
    "mobile": ("mobile", "ios", "android", "iphone", "flutter", "swift", "kotlin", "native", "devices"),
    "qa": ("qa", "testing", "test", "tester", "sdet", "quality", "regression", "defects", "automation"),
    "analyst": ("analyst", "dashboards", "dashboard", "reporting", "reports", "bi", "insights", "business", "intelligence"),
}


class ConceptEmbedder:
    """One dimension per concept, weighted by how many of its terms occur. Synonyms share a dimension."""

    def __init__(self) -> None:
        self.concepts = list(CONCEPT_TERMS)
        self._patterns = {c: [re.compile(rf"(?<![\w+#]){re.escape(t)}(?![\w+#])") for t in terms] for c, terms in CONCEPT_TERMS.items()}

    def embed(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for text in texts:
            lowered = text.lower()
            vec = [float(sum(1 for p in self._patterns[c] if p.search(lowered))) for c in self.concepts]
            norm = math.sqrt(sum(v * v for v in vec)) or 1.0
            vectors.append([v / norm for v in vec])
        return vectors


def load_fixtures() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    jobs = json.loads((FIXTURE_DIR / "jobs.json").read_text(encoding="utf-8"))
    queries = json.loads((FIXTURE_DIR / "queries.json").read_text(encoding="utf-8"))
    return jobs, queries


def tokens(text: str) -> list[str]:
    return _TOKEN.findall(text.lower())


def job_text(job: dict[str, Any]) -> str:
    return ". ".join([job["title"], job["role_family"], ", ".join(job["skills"]), job["description"]])


class BM25:
    def __init__(self, documents: list[list[str]], k1: float = 1.5, b: float = 0.75) -> None:
        self.docs = [Counter(doc) for doc in documents]
        self.lengths = [len(doc) for doc in documents]
        self.avg = sum(self.lengths) / max(len(documents), 1)
        self.k1, self.b = k1, b
        frequency: Counter[str] = Counter()
        for doc in self.docs:
            frequency.update(doc.keys())
        n = len(documents)
        self.idf = {term: math.log(1 + (n - df + 0.5) / (df + 0.5)) for term, df in frequency.items()}

    def score(self, query: list[str], index: int) -> float:
        doc, length = self.docs[index], self.lengths[index]
        total = 0.0
        for term in query:
            tf = doc.get(term, 0)
            if tf:
                total += self.idf.get(term, 0.0) * tf * (self.k1 + 1) / (tf + self.k1 * (1 - self.b + self.b * length / (self.avg or 1)))
        return total


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return dot / norm if norm else 0.0


def _passes(job: dict[str, Any], filters: dict[str, Any]) -> bool:
    if filters.get("work_mode") and job["work_mode"] != filters["work_mode"]:
        return False
    if filters.get("city") and job["city"].lower() != filters["city"].lower():
        return False
    return not (filters.get("min_salary") is not None and job["salary_max"] < filters["min_salary"])


def rank_query(jobs: list[dict[str, Any]], bm25: BM25, vectors: list[list[float]] | None, embedder: Embedder | None, query: str) -> dict[str, list[int]]:
    """Per-leg rankings (job ids, best first) after the same filters the real search applies."""
    parsed = parse_query(query)
    filters = parsed.filters.as_dict()
    text = parsed.text
    allowed = [i for i, job in enumerate(jobs) if _passes(job, filters)]
    q_tokens = tokens(text)
    keyword = sorted(((bm25.score(q_tokens, i), i) for i in allowed), key=lambda pair: (-pair[0], pair[1]))
    rankings = {"keyword": [jobs[i]["id"] for score, i in keyword if score > 0][:WINDOW]}
    if embedder is not None and vectors is not None and text:
        q_vec = embedder.embed([text])[0]
        semantic = sorted(((_cosine(q_vec, vectors[i]), i) for i in allowed), key=lambda pair: (-pair[0], pair[1]))
        rankings["semantic"] = [jobs[i]["id"] for score, i in semantic if score > 0][:WINDOW]
    return rankings


def ndcg_at_k(ranked: list[int], relevance: dict[str, int], k: int = K) -> float:
    gains = [2 ** relevance.get(str(item), 0) - 1 for item in ranked[:k]]
    dcg = sum(g / math.log2(i + 2) for i, g in enumerate(gains))
    ideal = sorted((2**grade - 1 for grade in relevance.values()), reverse=True)[:k]
    idcg = sum(g / math.log2(i + 2) for i, g in enumerate(ideal))
    return dcg / idcg if idcg else 0.0


def recall_at_k(ranked: list[int], relevance: dict[str, int], k: int = K) -> float:
    relevant = {int(item) for item, grade in relevance.items() if grade > 0}
    if not relevant:
        return 0.0
    return len(relevant & set(ranked[:k])) / min(k, len(relevant))


def evaluate(embedder: Embedder | None) -> dict[str, Any]:
    """Compare keyword-only and hybrid over every labelled query; returns per-query rows and the means."""
    jobs, queries = load_fixtures()
    bm25 = BM25([tokens(job_text(job)) for job in jobs])
    vectors = embedder.embed([job_text(job) for job in jobs]) if embedder is not None else None
    rows: list[dict[str, Any]] = []
    for item in queries:
        rankings = rank_query(jobs, bm25, vectors, embedder, item["query"])
        keyword = rankings["keyword"]
        hybrid = [doc for doc, _, _ in rrf_fuse(rankings)] if "semantic" in rankings else keyword
        rel = item["relevance"]
        rows.append(
            {
                "query": item["query"],
                "keyword_ndcg": ndcg_at_k(keyword, rel),
                "hybrid_ndcg": ndcg_at_k(hybrid, rel),
                "keyword_recall": recall_at_k(keyword, rel),
                "hybrid_recall": recall_at_k(hybrid, rel),
            }
        )
    mean = {key: sum(row[key] for row in rows) / len(rows) for key in ("keyword_ndcg", "hybrid_ndcg", "keyword_recall", "hybrid_recall")}
    return {"rows": rows, "mean": mean, "queries": len(rows), "jobs": len(jobs)}


def format_table(result: dict[str, Any], embedder_name: str) -> str:
    lines = [f"Embedder: {embedder_name}; {result['jobs']} jobs, {result['queries']} queries; metrics at k={K}", f"{'query':<52} {'kw nDCG':>8} {'hy nDCG':>8} {'kw rec':>7} {'hy rec':>7}"]
    for row in result["rows"]:
        lines.append(f"{row['query'][:51]:<52} {row['keyword_ndcg']:>8.3f} {row['hybrid_ndcg']:>8.3f} {row['keyword_recall']:>7.3f} {row['hybrid_recall']:>7.3f}")
    m = result["mean"]
    lines.append(f"{'MEAN':<52} {m['keyword_ndcg']:>8.3f} {m['hybrid_ndcg']:>8.3f} {m['keyword_recall']:>7.3f} {m['hybrid_recall']:>7.3f}")
    return "\n".join(lines)
