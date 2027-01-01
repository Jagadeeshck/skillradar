"""GET /resumes must not hang: score work is bounded, cached, and runs without an open DB transaction. Synthetic text only."""
from __future__ import annotations

import random
import time

import pytest
from seeker_helpers import make_resume
from sqlalchemy import event

from app.services import resume_scoring as scoring
from app.services import spellcheck

WORDS = ["built", "shipped", "scaled", "designed", "Kubernetes", "Postgres", "reliability", "pipeline", "latency", "cost", "customers", "migrated", "service", "platform", "team", "analytics", "dashboards", "onboarding", "throughput", "stakeholders", "refactored"]
def long_resume(pages: int = 6, seed: int = 1) -> str:
    """Several pages of synthetic CV text, with invented names and jargon that are not in the spelling word list."""
    rnd = random.Random(seed)
    lines = ["Alex Example", "alex.example@example.test | +44 7700 900123 | London", "", "SUMMARY", "Senior engineer across platforms and data systems.", "", "EXPERIENCE"]
    for job in range(pages * 3):
        lines.append(f"Senior Engineer, Zorblax{job} Ltd   Jan {2008 + job % 12} - Dec {2009 + job % 12}")
        for bullet in range(8):
            words = [rnd.choice(WORDS) for _ in range(rnd.randint(12, 22))]
            words[3] = f"Quentrix{job}x{bullet}"  # a word no dictionary knows
            lines.append("- " + " ".join(words) + (f" by {rnd.randint(5, 60)}%" if bullet % 3 == 0 else "") + ".")
    lines += ["", "EDUCATION", "BSc Computer Science, Example University, 2009", "", "SKILLS", "Python, SQL, Kubernetes, Docker, PostgreSQL"]
    return "\n".join(lines)
@pytest.fixture(autouse=True)
def fresh_cache():  # type: ignore[no-untyped-def]
    scoring.clear_cache()
    spellcheck._speller()  # load the dictionary once so timings below measure the checks, not the one-off load
    yield
    scoring.clear_cache()
def seeker(make_user, auth_headers):  # type: ignore[no-untyped-def]
    user = make_user("job_seeker")
    return user, auth_headers(user)
def add_resumes(db, user, count, pages=6):  # type: ignore[no-untyped-def]
    return [make_resume(db, user, skills=("Python", "SQL"), text=long_resume(pages, seed=i)) for i in range(count)]
# ------------------------------------------------------------ spelling
def test_scoring_never_computes_spelling_suggestions(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    def boom(*_a, **_k):  # type: ignore[no-untyped-def]
        raise AssertionError("suggestions are the slow part and scoring does not use them")
    monkeypatch.setattr(spellcheck, "_suggest", boom)
    started = time.perf_counter()
    result = scoring.analyse_text(long_resume(6), None, ["Python"])
    assert time.perf_counter() - started < 5
    assert result["raw"]["checks"]
def test_suggestions_are_capped_per_call(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    calls: list[str] = []
    monkeypatch.setattr(spellcheck, "_suggest", lambda word, _speller: calls.append(word) or [])
    issues = spellcheck.check_text(long_resume(6), "en-GB", (), None)
    assert sum(1 for i in issues if i.kind == "spelling") > spellcheck.MAX_SUGGESTIONS
    assert len(calls) <= spellcheck.MAX_SUGGESTIONS
def test_suggestions_stop_when_the_time_budget_is_spent(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(spellcheck, "SUGGEST_BUDGET_SECONDS", 0.0)
    calls: list[str] = []
    monkeypatch.setattr(spellcheck, "_suggest", lambda word, _speller: calls.append(word) or [])
    spellcheck.check_text(long_resume(2), "en-GB", (), None)
    assert calls == []
# ----------------------------------------------------------- the list
def test_list_of_ten_long_resumes_is_fast_and_caches(raw_client, db_session, make_user, auth_headers, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    user, headers = seeker(make_user, auth_headers)
    add_resumes(db_session, user, 10)
    real = scoring.analyse_text
    calls: list[int] = []
    monkeypatch.setattr(scoring, "analyse_text", lambda *a, **k: calls.append(1) or real(*a, **k))
    started = time.perf_counter()
    cold = raw_client.get("/resumes", headers=headers)
    cold_seconds = time.perf_counter() - started
    assert cold.status_code == 200 and len(cold.json()["items"]) == 10
    assert all(0 <= i["scores"]["resume_score"] <= 100 and 0 <= i["scores"]["ats_score"] <= 100 for i in cold.json()["items"])
    assert cold_seconds < 10  # the reported hang was minutes; this leaves room for a slow CI machine
    assert len(calls) == 10
    started = time.perf_counter()
    warm = raw_client.get("/resumes", headers=headers)
    assert time.perf_counter() - started < 3
    assert warm.json() == cold.json()
    assert len(calls) == 20  # called per resume, but every call after the first is a cache hit
    assert len(scoring._analysis_cache) == 10
def test_unchanged_text_is_analysed_once(db_session, make_user) -> None:  # type: ignore[no-untyped-def]
    user = make_user("job_seeker")
    resume = add_resumes(db_session, user, 1)[0]
    first = scoring.analyse_text(resume.extracted_text, resume.file_checks, ["Python"])
    assert scoring.analyse_text(resume.extracted_text, resume.file_checks, ["Python"]) is first
    resume.extracted_text += "\n- Added a new bullet with 40% fewer errors.\n"
    assert scoring.analyse_text(resume.extracted_text, resume.file_checks, ["Python"]) is not first
    assert scoring.analyse_text(resume.extracted_text, {"file_type": "pdf", "page_count": 1}, ["Python"]) is not first
def test_cache_is_bounded() -> None:
    for i in range(scoring._CACHE_MAX + 5):
        scoring.analyse_text(f"Sam Example\nsam@example.test\nSKILLS\nPython {i}\n", None, [])
    assert len(scoring._analysis_cache) == scoring._CACHE_MAX
def test_replacing_the_file_invalidates_the_score(raw_client, make_user, auth_headers) -> None:  # type: ignore[no-untyped-def]
    _, headers = seeker(make_user, auth_headers)
    good = long_resume(1).encode()
    created = raw_client.post("/resumes", files={"file": ("cv.txt", good, "text/plain")}, headers=headers)
    assert created.status_code == 201
    rid = created.json()["id"]
    before = raw_client.get("/resumes", headers=headers).json()["items"][0]["scores"]
    bare = b"Sam Placeholder\nI like computers.\n"
    assert raw_client.put(f"/resumes/{rid}/file", files={"file": ("cv.txt", bare, "text/plain")}, headers=headers).status_code == 200
    after = raw_client.get("/resumes", headers=headers).json()["items"][0]["scores"]
    assert after != before and 0 <= after["resume_score"] < before["resume_score"]
def test_upload_warms_the_cache(raw_client, make_user, auth_headers) -> None:  # type: ignore[no-untyped-def]
    _, headers = seeker(make_user, auth_headers)
    assert raw_client.post("/resumes", files={"file": ("cv.txt", long_resume(2).encode(), "text/plain")}, headers=headers).status_code == 201
    assert len(scoring._analysis_cache) == 1
# --------------------------------------------- transactions and queries
def test_no_db_transaction_is_open_during_the_cpu_bound_work(raw_client, db_session, make_user, auth_headers, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    user, headers = seeker(make_user, auth_headers)
    add_resumes(db_session, user, 3, pages=1)
    open_during_work: list[bool] = []
    real = scoring.analyse_text
    def watch(*args, **kwargs):  # type: ignore[no-untyped-def]
        open_during_work.append(db_session.in_transaction())
        return real(*args, **kwargs)
    monkeypatch.setattr(scoring, "analyse_text", watch)
    assert raw_client.get("/resumes", headers=headers).status_code == 200
    assert open_during_work == [False, False, False]
def test_skills_catalogue_and_targets_are_loaded_once_per_list(raw_client, db_session, make_user, auth_headers) -> None:  # type: ignore[no-untyped-def]
    from app.models import Skill
    user, headers = seeker(make_user, auth_headers)
    for name in ("Python", "SQL", "Docker"):
        db_session.add(Skill(name=name))
    db_session.commit()
    add_resumes(db_session, user, 8, pages=1)
    statements: list[str] = []
    bind = db_session.get_bind()
    def record(_conn, _cursor, statement, *_rest):  # type: ignore[no-untyped-def]
        statements.append(statement)
    event.listen(bind, "before_cursor_execute", record)
    try:
        assert raw_client.get("/resumes", headers=headers).status_code == 200
    finally:
        event.remove(bind, "before_cursor_execute", record)
    assert sum("FROM skills" in s and "job_skills" not in s for s in statements) <= 1
    assert sum("FROM agent_preferences" in s for s in statements) <= 1
    assert len(statements) < 40  # was about 6 per resume
def test_list_returns_without_scores_when_the_budget_is_spent(raw_client, db_session, make_user, auth_headers, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    user, headers = seeker(make_user, auth_headers)
    add_resumes(db_session, user, 3, pages=1)
    monkeypatch.setattr(scoring, "LIST_BUDGET_SECONDS", 0.0)
    body = raw_client.get("/resumes", headers=headers)
    assert body.status_code == 200
    assert [i["scores"] for i in body.json()["items"]] == [None, None, None]
