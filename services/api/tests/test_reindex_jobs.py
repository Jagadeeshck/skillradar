from __future__ import annotations

from search_helpers import FakeES, make_indexer
from seeker_helpers import make_job

from app.ai.embeddings import HashingFakeEmbeddings
from app.scripts.reindex_jobs import reindex
from app.services.search import JOB_ALIAS, JOB_INDEX_V1, JOB_INDEX_V2, JobSearchIndexer, job_to_document


def _seed(db, n=3):
    return [make_job(db, title=f"Job {i}", company=f"Co{i}") for i in range(n)]


def test_swap_moves_alias_in_one_call_and_never_deletes_v1(db_session):
    _seed(db_session, 3)
    es = FakeES(count=3, aliases={JOB_ALIAS: [JOB_INDEX_V1]}, existing={JOB_INDEX_V1})
    report = reindex(db_session, make_indexer(es, HashingFakeEmbeddings()), batch=2)
    assert report["status"] == "ok" and report["swapped"] is True and report["indexed"] == 3
    names = [call[0] for call in es.indices.calls]
    assert names.count("update_aliases") == 1 and "delete" not in names
    assert names.index("create") < names.index("refresh") < names.index("update_aliases")
    actions = next(call[1] for call in es.indices.calls if call[0] == "update_aliases")
    assert actions == [{"remove": {"index": JOB_INDEX_V1, "alias": JOB_ALIAS}}, {"add": {"index": JOB_INDEX_V2, "alias": JOB_ALIAS}}]
    assert len(es.bulks) == 2  # 3 jobs in batches of 2


def test_count_mismatch_refuses_to_swap(db_session):
    _seed(db_session, 3)
    es = FakeES(count=2, existing={JOB_INDEX_V1})
    report = reindex(db_session, make_indexer(es), batch=10)
    assert report["status"] == "count_mismatch" and report["swapped"] is False
    names = [call[0] for call in es.indices.calls]
    assert "update_aliases" not in names and "delete" not in names


def test_no_swap_flag_and_dry_run(db_session):
    _seed(db_session, 2)
    es = FakeES(count=2, existing={JOB_INDEX_V1})
    assert reindex(db_session, make_indexer(es), swap=False)["swapped"] is False
    assert "update_aliases" not in [c[0] for c in es.indices.calls]
    fresh = FakeES(count=0)
    report = reindex(db_session, make_indexer(fresh), dry_run=True)
    assert report["status"] == "dry_run" and not fresh.bulks and not fresh.indices.calls


def test_rerun_is_idempotent_when_alias_already_on_v2(db_session):
    _seed(db_session, 1)
    es = FakeES(count=1, aliases={JOB_ALIAS: [JOB_INDEX_V2]}, existing={JOB_INDEX_V2})
    report = reindex(db_session, make_indexer(es))
    assert report["swapped"] is True
    actions = next(call[1] for call in es.indices.calls if call[0] == "update_aliases")
    assert actions == [{"add": {"index": JOB_INDEX_V2, "alias": JOB_ALIAS}}]
    assert "create" not in [c[0] for c in es.indices.calls]


def test_bulk_documents_carry_vectors_and_survive_embedder_failure(db_session):
    jobs = _seed(db_session, 2)

    class Broken:
        def embed(self, texts):
            raise RuntimeError("model missing")

    es = FakeES()
    assert make_indexer(es, HashingFakeEmbeddings(8)).bulk_index(jobs)["indexed"] == 2
    assert all(len(doc["embedding"]) == 8 for doc in es.bulks[0][1::2])
    es2 = FakeES()
    assert make_indexer(es2, Broken()).bulk_index(jobs) == {"indexed": 2, "failed": 0}
    assert all("embedding" not in doc for doc in es2.bulks[0][1::2])


def test_index_job_writes_to_v2_with_a_vector(db_session):
    job = make_job(db_session)
    class Client:
        def __init__(self): self.indexed = []
        class indices:  # noqa: N801
            exists = staticmethod(lambda index: True)
            exists_alias = staticmethod(lambda name: True)
        def index(self, index, id, document): self.indexed.append((index, id, document))
    client = Client()
    assert JobSearchIndexer(client=client, embedder=HashingFakeEmbeddings(4)).index_job(job) is True  # type: ignore[arg-type]
    index, doc_id, document = client.indexed[0]
    assert index == JOB_INDEX_V2 and doc_id == str(job.id) and len(document["embedding"]) == 4
    assert {k: v for k, v in document.items() if k != "embedding"} == {k: v for k, v in job_to_document(job).items()}


def test_read_index_prefers_alias_and_falls_back_to_v1():
    assert make_indexer(FakeES(aliases={JOB_ALIAS: [JOB_INDEX_V2]})).read_index() == JOB_ALIAS
    assert make_indexer(FakeES()).read_index() == JOB_INDEX_V1


def test_fresh_install_points_alias_at_v2_on_first_ensure_index():
    es = FakeES()
    indexer = make_indexer(es)
    assert indexer.ensure_index() is True
    assert es.indices.aliases == {JOB_ALIAS: [JOB_INDEX_V2]}
    assert indexer.read_index() == JOB_ALIAS
    calls_before = len(es.indices.calls)
    assert indexer.ensure_index() is True  # idempotent: no second alias change
    assert "update_aliases" not in [c[0] for c in es.indices.calls[calls_before:]]


def test_existing_v1_install_keeps_reading_v1_until_reindex_swaps():
    es = FakeES(existing={JOB_INDEX_V1})
    indexer = make_indexer(es)
    assert indexer.ensure_index() is True
    assert "update_aliases" not in [c[0] for c in es.indices.calls]
    assert indexer.read_index() == JOB_INDEX_V1

def test_reindex_counts_and_indexes_only_open_jobs(db_session):
    _seed(db_session, 2)
    make_job(db_session, title="Gone", company="Gone Co", status="closed")
    es = FakeES(count=2, aliases={JOB_ALIAS: [JOB_INDEX_V1]}, existing={JOB_INDEX_V1})
    report = reindex(db_session, make_indexer(es), batch=10)
    assert report["postgres_jobs"] == 2 and report["status"] == "ok"
    assert sum(len(ops) // 2 for ops in es.bulks) == 2
    assert all(doc["title"] != "Gone" for ops in es.bulks for doc in ops[1::2])
