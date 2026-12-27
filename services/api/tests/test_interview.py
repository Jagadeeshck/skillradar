from __future__ import annotations
from doc_helpers import sample_content
from seeker_helpers import make_job
from app.core.config import settings
from app.services.interview import build_prep, company_summary, load_bank
def test_job_prep_topics_questions_and_checklist(db_session):
    job = make_job(db_session, title="Platform Engineer", company="Globex Test Ltd", role_family="Platform Engineering",
                   skills=[("Kubernetes", True, True), ("Python", False, True), ("Terraform", False, False), ("Obscure Tool", False, False)])
    title, prep = build_prep(db_session, sample_content(), job)
    assert title == "Interview prep: Platform Engineer at Globex Test Ltd"
    assert [t["skill"] for t in prep["topics"]] == ["Kubernetes", "Python", "Obscure Tool", "Terraform"]
    assert [t["user_has"] for t in prep["topics"]] == [True, True, False, True]
    skills = [q["skill"] for q in prep["technical"]]
    assert skills[:2] == ["Kubernetes", "Kubernetes"] and "Obscure Tool" not in skills
    assert any(q["skill"] is None for q in prep["technical"])  # generic Platform Engineering question
    assert all(q["expected_points"] for q in prep["technical"])
    assert [c["key"] for c in prep["checklist"]] == ["research_company", "review_job", "star_stories", "questions_to_ask", "logistics"]
    assert not any(c["done"] for c in prep["checklist"])
    assert prep["company_summary"]["name"] == "Globex Test Ltd"
def test_behavioural_prompts_use_only_the_users_own_experience(db_session):
    job = make_job(db_session)
    content = sample_content()
    _, prep = build_prep(db_session, content, job)
    behavioural = prep["behavioural"]
    assert len(behavioural) == 8 == len(load_bank()["behavioural"])
    employers = {e["employer"] for e in content["experience"]}
    titles = {e["title"] for e in content["experience"]}
    for item in behavioural:
        assert item["experience"]["employer"] in employers and item["experience"]["title"] in titles
        assert item["experience"]["employer"] in item["prompt"]
    by_key = {item["key"]: item for item in behavioural}
    assert by_key["star-initiative"]["experience"]["employer"] == "Acme Synthetic Ltd"  # "built ... pipelines", "Migrated" overlap
    assert by_key["star-deadline"]["experience"]["employer"] == "Example Labs"  # "Migrated", "release" overlap
def test_no_experience_gives_prompts_without_references(db_session):
    _, prep = build_prep(db_session, {"contact": {}, "experience": [], "skills": ["Python"]}, make_job(db_session))
    assert all(item["experience"] is None and "Think about your time" not in item["prompt"] for item in prep["behavioural"])
def test_role_prep_has_no_company_summary(db_session):
    make_job(db_session, role_family="Backend Engineering", skills=[("Python", True, True), ("Docker", False, False)])
    make_job(db_session, role_family="Backend Engineering", skills=[("Python", True, True)])
    title, prep = build_prep(db_session, sample_content(), None, "Backend Engineering")
    assert title == "Interview prep: Backend Engineering"
    assert prep["company_summary"] is None
    assert [t["skill"] for t in prep["topics"]][:2] == ["Python", "Docker"]
    assert [c["key"] for c in prep["checklist"]] == ["review_role", "star_stories", "questions_to_ask", "logistics"]
def test_company_summary_from_rows_and_salary_gate(db_session):
    first = make_job(db_session, company="Initial Test Co", city="Leeds", country="United Kingdom", work_mode="hybrid", salary_min_annual=50000, salary_max_annual=70000, currency="GBP", skills=[("Python", True, True)])
    company = first.company
    company.industry = "Software"
    for i in range(3):
        make_job(db_session, company="Initial Test Co", city="Leeds", country="United Kingdom", work_mode="remote", salary_min_annual=60000 + i, salary_max_annual=80000, currency="GBP", skills=[("Python", False, True), ("Docker", False, False)])
    make_job(db_session, company="Initial Test Co", status="closed", skills=[("Rust", False, False)])
    db_session.commit()
    summary = company_summary(db_session, company)
    assert summary["open_jobs"] == 4 and summary["industry"] == "Software"
    assert summary["top_skills"][0] == {"skill": "Python", "count": 4}
    assert summary["locations"] == [{"location": "Leeds, United Kingdom", "count": 4}]
    assert summary["work_modes"] == {"hybrid": 1, "remote": 3}
    assert settings.min_salary_sample == 5 and summary["salary"] is None  # 4 priced jobs is below the sample
    make_job(db_session, company="Initial Test Co", salary_min_annual=40000, salary_max_annual=90000, currency="GBP")
    salary = company_summary(db_session, company)["salary"]
    assert salary == {"min": 40000.0, "max": 90000.0, "currency": "GBP", "sample": 5}
def test_no_company_gives_no_summary(db_session):
    assert company_summary(db_session, None) is None
