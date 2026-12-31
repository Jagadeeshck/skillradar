from __future__ import annotations
import re
from seeker_helpers import make_job, make_resume
from app.models import ResumeProfile
from app.services.context_ranker import context_rank
from app.services.fit_scale import to_percent
from app.services.legacy_ranker import legacy_rank
from app.services.matching_eval import FIXTURE_DIR, bad_rate_at_k, build_jobs, build_resume, evaluate_ranker, format_table, load_fixtures, precision_at_k
from app.services.resume_parser import extract_years_experience
from app.services.resume_structure import parse_resume_structure
from app.services.search_eval import ConceptEmbedder
from app.services.semantic_profile import build_semantic_profile, score_job_fit
from app.services.career_taxonomy import load_taxonomy
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE = re.compile(r"\+?\d[\d\s().-]{7,}\d")
def test_fixtures_load_and_validate():
    data = load_fixtures()
    ids = [row["id"] for row in data.job_rows]
    assert len(ids) == len(set(ids)) >= 150
    assert len(data.resume_texts) == 8 and set(data.resume_texts) == set(data.resume_meta) == set(data.grades)
    for resume_id, grades in data.grades.items():
        assert set(grades) == {str(i) for i in ids}, resume_id  # every label id exists and every job is labelled
        assert set(grades.values()) <= {0, 1, 2}
        assert sum(1 for g in grades.values() if g == 2) >= 8, resume_id
        assert sum(1 for g in grades.values() if g == 1) >= 8, resume_id
    for row in data.job_rows:
        assert "Requirements / Must have:" in row["description"] and "Nice to have / Bonus:" in row["description"], row["id"]
        assert row["skills"] and row["country_code"] and row["work_mode"] and row["remote_policy"] and row["seniority"] and row["role_family"]
        for resume_id in row["meta"]["distractor_for"]:
            assert data.grades[resume_id][str(row["id"])] == 0, (resume_id, row["id"])
    families = {row["meta"]["family"] for row in data.job_rows}
    assert {family.id for family in load_taxonomy().families} <= families
    assert {"solutions-engineer", "qa-test", "marketing", "executive"} <= families
    kinds = {row["meta"]["kind"] for row in data.job_rows}
    assert {"role", "distractor", "intern"} <= kinds
def test_resumes_parse_with_the_real_pipeline_and_hold_no_contact_details():
    data = load_fixtures()
    for resume_id, text in data.resume_texts.items():
        assert not EMAIL.search(text) and not PHONE.search(text), resume_id
        resume = build_resume(text)
        assert resume.titles and resume.extracted_skills, resume_id
        structure = parse_resume_structure(text)
        assert len(structure["experience"]) >= 2, resume_id
        assert all(entry["start"] and entry["bullets"] for entry in structure["experience"]), resume_id
        assert extract_years_experience(text) and extract_years_experience(text) > 1
    for name in ("jobs.json", "labels.json"):
        body = (FIXTURE_DIR / name).read_text(encoding="utf-8")
        assert not EMAIL.search(body) and not re.search(r"https?://", body)
def test_metric_functions_on_hand_computed_inputs():
    grades = [2, 0, 1, 0, 2, 0, 0, 0, 0, 0, 2]  # the 11th is outside the top 10
    assert precision_at_k(grades) == 0.3
    assert precision_at_k(grades, strict=True) == 0.2
    assert bad_rate_at_k(grades) == 0.7
    assert precision_at_k([]) == 0.0 and bad_rate_at_k([]) == 0.0
    assert precision_at_k([1, 2], k=10) == 1.0 and bad_rate_at_k([0, 1]) == 0.5
def test_evaluate_ranker_with_a_perfect_and_a_reversed_ranker():
    data = load_fixtures()
    def perfect(resume, jobs):  # type: ignore[no-untyped-def]
        rid = next(k for k, v in data.resume_texts.items() if build_resume(v).extracted_text == resume.extracted_text)
        return [(job, 1.0) for job in sorted(jobs, key=lambda j: -data.grades[rid][str(j.id)])]
    best = evaluate_ranker(perfect, data)
    assert best["macro"]["ndcg"] == 1.0 and best["macro"]["bad_rate"] == 0.0 and best["macro"]["precision"] == 1.0
    worst = evaluate_ranker(lambda resume, jobs: [(job, 0.0) for job in sorted(jobs, key=lambda j: -j.id)], data)
    assert worst["macro"]["ndcg"] < best["macro"]["ndcg"]
    assert set(worst["confusion"]) == {meta["family"] for meta in data.resume_meta.values()}
def test_legacy_baseline_is_deterministic_and_shows_the_problem():
    first = evaluate_ranker(lambda resume, jobs: legacy_rank(resume, jobs, None))
    second = evaluate_ranker(lambda resume, jobs: legacy_rank(resume, jobs, None))
    assert first["macro"] == second["macro"] and [r["top"] for r in first["rows"]] == [r["top"] for r in second["rows"]]
    assert first["macro"]["bad_rate"] > 0.2  # keyword matching puts irrelevant jobs in the top 10
    hybrid = evaluate_ranker(lambda resume, jobs: legacy_rank(resume, jobs, ConceptEmbedder()))
    assert hybrid["macro"]["bad_rate"] > 0.2
    assert all(0.35 <= entry["fit"] <= 1.0 for row in first["rows"] for entry in row["top"])
    assert "MACRO" in format_table(first, "legacy keyword")
def test_context_ranker_beats_the_legacy_baseline_by_the_agreed_margins():
    legacy = evaluate_ranker(lambda resume, jobs: legacy_rank(resume, jobs, None))["macro"]
    for name, embedder, floor, ceiling in (("keyword", None, 0.90, 0.10), ("hybrid", ConceptEmbedder(), 0.88, 0.13)):
        result = evaluate_ranker(lambda resume, jobs, e=embedder: context_rank(resume, jobs, e))
        macro = result["macro"]
        assert macro["precision"] >= legacy["precision"] + 0.15, name  # measured 0.95 / 0.93 against legacy 0.66
        assert macro["precision"] >= floor and macro["bad_rate"] <= ceiling and macro["bad_rate"] <= legacy["bad_rate"] / 2, name
        worst = {row["resume"]: row["bad_rate"] for row in result["rows"]}
        assert worst["elasticsearch-search-engineer"] <= 0.2 and worst["observability-sre"] <= 0.2 and worst["junior-career-changer"] <= 0.2, name
        assert worst["senior-engineering-manager"] <= 0.4 and worst["tool-lister-support-qa"] <= 0.2, name
        assert all(isinstance(to_percent(entry["fit"]), int) for row in result["rows"] for entry in row["top"])
def test_context_ranker_is_deterministic_and_has_no_floor():
    first = evaluate_ranker(lambda resume, jobs: context_rank(resume, jobs, None))
    second = evaluate_ranker(lambda resume, jobs: context_rank(resume, jobs, None))
    assert [r["top"] for r in first["rows"]] == [r["top"] for r in second["rows"]]
    data = load_fixtures()
    jobs = build_jobs(data.job_rows)
    fits = [fit for _, fit in context_rank(build_resume(data.resume_texts["frontend-developer"]), jobs)]
    assert min(fits) < 0.35  # the legacy ranking never went below 0.35
def test_legacy_rank_scores_a_job_exactly_like_score_job_fit(db_session, make_user):
    user = make_user("job_seeker")
    make_resume(db_session, user, skills=("Python", "Kafka"), target_roles=("Data Engineering",), seniority="Senior")
    job = make_job(db_session, "Senior Data Engineer", skills=[("Python", True, True), ("Kafka", True, False), ("Airflow", False, False)], role_family="Data Engineering")
    resume = db_session.query(ResumeProfile).first()
    ranked = legacy_rank(resume, [job])
    assert ranked[0][0].id == job.id and ranked[0][1] == score_job_fit(build_semantic_profile(resume), resume, job, None)[0]
def test_build_jobs_creates_transient_objects_only():
    jobs = build_jobs(load_fixtures().job_rows[:5])
    assert all(job.id and job.skills and job.company.name for job in jobs)
