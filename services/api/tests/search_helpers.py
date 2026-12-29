from __future__ import annotations

from typing import Any

from app.services.search import JobSearchIndexer


class FakeIndices:
    def __init__(self, existing: set[str] | None = None, aliases: dict[str, list[str]] | None = None) -> None:
        self.existing = existing if existing is not None else set()
        self.aliases = aliases if aliases is not None else {}
        self.calls: list[tuple[str, Any]] = []

    def exists(self, index: str) -> bool:
        return index in self.existing

    def exists_alias(self, name: str) -> bool:
        return bool(self.aliases.get(name))

    def get_alias(self, name: str) -> dict[str, Any]:
        return {index: {"aliases": {name: {}}} for index in self.aliases.get(name, [])}

    def create(self, index: str, **body: Any) -> None:
        self.existing.add(index)
        self.calls.append(("create", index))

    def refresh(self, index: str) -> None:
        self.calls.append(("refresh", index))

    def update_aliases(self, actions: list[dict[str, Any]]) -> None:
        self.calls.append(("update_aliases", actions))
        for action in actions:
            for kind, spec in action.items():
                indices = self.aliases.setdefault(spec["alias"], [])
                if kind == "add" and spec["index"] not in indices:
                    indices.append(spec["index"])
                elif kind == "remove" and spec["index"] in indices:
                    indices.remove(spec["index"])

    def delete(self, index: str) -> None:  # must never be called
        self.calls.append(("delete", index))


class FakeES:
    """Records every request; returns canned ids for the BM25 and kNN legs. Set a *_error to raise instead."""

    def __init__(self, bm25: list[int] | None = None, knn: list[int] | None = None, count: int = 0, aliases: dict[str, list[str]] | None = None, existing: set[str] | None = None) -> None:
        self.bm25_ids = bm25 or []
        self.knn_ids = knn or []
        self.bm25_error: Exception | None = None
        self.knn_error: Exception | None = None
        self.bm25_fn: Any = None  # optional callable(body) -> ids, to answer differently per filter set
        self.knn_fn: Any = None
        self.knn_scores: dict[int, float] = {}
        self.doc_count = count
        self.searches: list[dict[str, Any]] = []
        self.bulks: list[list[dict[str, Any]]] = []
        self.indices = FakeIndices(existing, aliases)

    def search(self, index: str, **body: Any) -> dict[str, Any]:
        self.searches.append({"index": index, **body})
        if "knn" in body:
            if self.knn_error:
                raise self.knn_error
            ids = self.knn_fn(body) if self.knn_fn else self.knn_ids
        else:
            if self.bm25_error:
                raise self.bm25_error
            ids = self.bm25_fn(body) if self.bm25_fn else self.bm25_ids
        return {"hits": {"hits": [{"_id": str(i), **({"_score": self.knn_scores[i]} if i in self.knn_scores else {})} for i in ids]}}

    def bulk(self, operations: list[dict[str, Any]]) -> dict[str, Any]:
        self.bulks.append(operations)
        return {"errors": False, "items": [{"index": {"_id": op["index"]["_id"]}} for op in operations[::2]]}

    def count(self, index: str) -> dict[str, int]:
        return {"count": self.doc_count}


def make_indexer(client: FakeES, embedder: Any = None) -> JobSearchIndexer:
    return JobSearchIndexer(client=client, embedder=embedder)  # type: ignore[arg-type]
