"""Job understanding: must-have vs nice-to-have, years asked, family and level from the title. Synthetic postings."""
from __future__ import annotations

from app.services.job_understanding import build_job_profile, split_sections, years_in
from app.services.matching_eval import build_jobs


def job(title="Senior Elasticsearch Engineer", description="", skills=(), seniority="Senior", role_family="Search Engineering"):
    row = {
        "id": 1, "title": title, "company": "Fathom Data", "description": description, "role_family": role_family, "seniority": seniority,
        "country_code": "GB", "city": "London", "work_mode": "remote", "remote_policy": "Remote",
        "skills": [{"name": n, "is_core": c, "is_required": r} for n, c, r in skills],
    }
    return build_jobs([row])[0]


DESCRIPTION = """Fathom Data builds analytics on AWS and Kubernetes for retail.

About the role
Own our search stack.

Requirements / Must have:
- 5+ years in a similar role
- 3+ years of Elasticsearch
- Hands-on experience with Python

Nice to have / Bonus:
- Experience with Kibana
- Terraform
"""


def test_must_vs_nice_sections_and_boilerplate_mentions():
    profile = build_job_profile(job(description=DESCRIPTION))
    assert set(profile.must) == {"Elasticsearch", "Python"}
    assert set(profile.nice) == {"Kibana", "Terraform"}
    assert {"AWS", "Kubernetes"} <= set(profile.mentioned) and not {"AWS", "Kubernetes"} & set(profile.must)  # company intro: tangential
    assert profile.has_sections


def test_years_required_general_and_per_skill():
    profile = build_job_profile(job(description=DESCRIPTION))
    assert profile.years_required == 5 and profile.skill_years == {"Elasticsearch": 3}
    assert years_in("at least 7 years of Elasticsearch\n3-5 years in data\nno numbers") == [(7.0, "at least 7 years of Elasticsearch"), (3.0, "3-5 years in data")]


def test_falls_back_to_skill_flags_without_sections():
    profile = build_job_profile(job(description="We build search.", skills=[("Elasticsearch", True, True), ("Kibana", False, False), ("Python", False, True)]))
    assert set(profile.must) == {"Elasticsearch", "Python"} and profile.nice == ("Kibana",) and not profile.has_sections


def test_family_and_level_from_title_first():
    senior = build_job_profile(job())
    assert senior.families == ("search-engineer",) and senior.level == 4
    lead = build_job_profile(job(title="Lead Site Reliability Engineer", seniority="Mid", role_family="Platform Engineering"))
    assert lead.level == 5 and "platform-sre" in lead.families
    manager = build_job_profile(job(title="Engineering Manager, Backend", seniority=None, role_family="Backend Engineering"))
    assert (manager.track, manager.level) == ("mgmt", 5)
    assert build_job_profile(job(title="Data Engineering Intern", seniority="Graduate", role_family="Data Engineering")).level == 1


def test_level_falls_back_to_seniority_text_then_years():
    assert build_job_profile(job(title="Search Engineer", seniority="Junior")).level == 2
    assert build_job_profile(job(title="Search Engineer", seniority=None, description="Requirements:\n- 6+ years of Elasticsearch")).level == 4


def test_legacy_family_does_not_rescue_a_sales_or_qa_title():
    sales = build_job_profile(job(title="Sales Engineer, Search Platform", role_family="Search Engineering"))
    assert "search-engineer" not in sales.families
    qa = build_job_profile(job(title="Junior QA Engineer", role_family="Search Engineering", seniority="Junior"))
    assert qa.families == ()


def test_split_sections_names_and_empty_input():
    assert set(split_sections(DESCRIPTION)) == {"other", "must", "nice"}
    assert split_sections("") == {}
