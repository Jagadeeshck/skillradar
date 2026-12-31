"""Context ranker: components, caps, hidden families, calibration, no floor, optional embedder. Synthetic data only."""
from __future__ import annotations

from datetime import date

import pytest

from app.ai.embeddings import HashingFakeEmbeddings
from app.models import AgentPreferences
from app.services.context_ranker import ResumeScorer, context_rank, rank_jobs, score_job_for_resume
from app.services.experience_profile import build_experience_profile
from app.services.fit_scale import to_percent
from app.services.job_understanding import build_job_profile
from app.services.matching_eval import build_jobs, build_resume

TODAY = date(2026, 6, 1)
SEARCH_RESUME = """Experience
Senior Elasticsearch Engineer
Quillon Data
Jan 2019 - Present
- Ran Elasticsearch clusters, tuned relevance with Query DSL and built Kibana dashboards for observability.
- Wrote Python indexing services and Logstash pipelines.
Search Developer
Halden Marketplace
Jan 2016 - Dec 2018
- Introduced Elasticsearch for listing search and moved ingestion to Kafka.
Skills
Elasticsearch, Kibana, Logstash, Python, Kafka, Docker
"""
JD = """Requirements / Must have:
- 4+ years of Elasticsearch
- Hands-on experience with Python

Nice to have / Bonus:
- Experience with Kibana
"""


def row(job_id, title, skills, seniority="Senior", family="Search Engineering", description=JD):
    return {
        "id": job_id, "title": title, "company": f"Co{job_id}", "description": description, "role_family": family, "seniority": seniority,
        "country_code": "GB", "city": "London", "work_mode": "remote", "remote_policy": "Remote",
        "skills": [{"name": n, "is_core": True, "is_required": True} for n in skills],
    }


@pytest.fixture()
def profile():
    return build_experience_profile(SEARCH_RESUME, TODAY)


def score(profile, title="Senior Elasticsearch Engineer", skills=("Elasticsearch", "Python"), states=None, prefs=None, **kw):
    job = build_jobs([row(1, title, skills, **kw)])[0]
    return score_job_for_resume(profile, build_job_profile(job), prefs, states)


def test_strong_match_reaches_ninety_with_evidence_strings(profile):
    result = score(profile)
    assert result.percent >= 90 and result.level == "strong" and not result.caps
    assert any("Elasticsearch" in line and "last used in your current role" in line for line in result.why_fits)
    assert any(line.startswith("Senior level matches") for line in result.why_fits)
    assert result.why_not == [] and result.missing == []


def test_no_floor_unrelated_job_scores_low_not_thirty_five(profile):
    result = score(profile, title="Pastry Chef", skills=("Python",), family="Hospitality", description="Bake bread.")
    assert result.fit <= 0.40 and result.percent < 50 and result.level == "weak"  # the old ranking showed 35+% for anything


def test_keyword_only_overlap_is_capped_at_forty(profile):
    result = score(profile, title="Marketing Analyst", skills=("Elasticsearch", "Python"), family="Marketing")
    assert result.fit <= 0.40 and any("keyword overlap" in c for c in result.caps)
    assert any("role" in line for line in result.why_not)


def test_seniority_both_directions_and_two_level_cap(profile):
    same = score(profile, title="Senior Elasticsearch Engineer")
    below = score(profile, title="Elasticsearch Engineer", seniority="Mid")
    above = score(profile, title="Lead Elasticsearch Engineer", seniority="Lead")
    far_below = score(profile, title="Junior Elasticsearch Engineer", seniority="Junior")
    far_above = score(profile, title="Principal Elasticsearch Engineer", seniority="Principal")
    assert same.components["seniority"] == 1.0 and below.components["seniority"] == 0.75 and above.components["seniority"] == 0.7
    assert far_below.components["seniority"] <= 0.25 and far_below.fit <= 0.5 and far_above.fit <= 0.5
    assert same.fit > below.fit > far_below.fit and same.fit > above.fit


def test_manager_against_individual_contributor_track(profile):
    result = score(profile, title="Engineering Manager, Search", seniority="Manager")
    assert result.components["seniority"] == 0.2 and result.fit <= 0.69 and any("management" in c for c in result.caps)


def test_hidden_family_is_demoted_and_flagged_pinned_gets_a_bonus(profile):
    base = score(profile, title="Search Engineer", seniority="Mid")
    families = build_job_profile(build_jobs([row(1, "Search Engineer", ("Elasticsearch", "Python"), seniority="Mid")])[0]).families
    hidden = score(profile, title="Search Engineer", seniority="Mid", states={f: "hidden" for f in families})
    pinned = score(profile, title="Search Engineer", seniority="Mid", states={"search-engineer": "pinned"})
    assert hidden.hidden and hidden.fit == pytest.approx(base.fit * 0.4, abs=0.001) and "You hid this role family" in hidden.why_not
    assert pinned.pinned and pinned.fit > base.fit


def test_ninety_needs_coverage_and_weak_coverage_is_capped(profile):
    gaps = score(profile, skills=("Elasticsearch", "Python", "Terraform", "Spark", "Airflow"), description="")
    assert gaps.percent < 90 and "Missing must-have: Terraform, Spark, Airflow" in gaps.why_not
    weak = score(profile, skills=("Terraform", "Spark", "Airflow"), description="")
    assert weak.fit <= 0.65 and any("fewer than half" in c for c in weak.caps)


def test_listed_only_skill_counts_less_than_role_evidence():
    listed = build_experience_profile("Experience\nBackend Engineer\nAcme\nJan 2020 - Present\n- Wrote Go services.\nSkills\nGo, Terraform\n", TODAY)
    entry = score(listed, title="Backend Engineer", skills=("Go", "Terraform"), family="Backend Engineering", description="")
    assert entry.components["must_have"] < 1.0 and any("You list Terraform" in line for line in entry.why_fits)


def test_preferences_are_soft_never_a_filter(profile):
    prefs = AgentPreferences(user_id="u", countries=["DE"], work_modes=["onsite"])
    plain, with_prefs = score(profile), score(profile, prefs=prefs)
    assert with_prefs.fit > 0.9 and plain.raw - with_prefs.raw <= 0.05


def test_no_dated_roles_is_capped_and_never_invents():
    skills_only = build_experience_profile("Skills: Elasticsearch, Python, Kibana", TODAY)
    result = score(skills_only)
    assert result.fit <= 0.65 and any("dated" in line for line in result.why_not)


@pytest.mark.parametrize("embedder", [None, HashingFakeEmbeddings()])
def test_runs_with_and_without_an_embedder_and_percent_is_an_integer(embedder):
    resume = build_resume(SEARCH_RESUME)
    jobs = build_jobs([row(1, "Senior Elasticsearch Engineer", ("Elasticsearch", "Python")), row(2, "Pastry Chef", ("Baking",), family="Hospitality", description="Bake.")])
    ranked = context_rank(resume, jobs, embedder)
    assert [job.id for job, _ in ranked] == [1, 2]
    assert all(isinstance(to_percent(fit), int) and 0 <= to_percent(fit) <= 100 for _, fit in ranked)
    assert ResumeScorer(resume, embedder=embedder).score(jobs[0]).percent == to_percent(ranked[0][1])


def test_rank_ties_break_on_the_uncapped_score(profile):
    jobs = build_jobs([row(1, "Marketing Analyst", ("Elasticsearch",), seniority="Mid", family="Marketing", description=""), row(2, "Sales Analyst", ("Elasticsearch", "Python"), family="Sales", description="")])
    ranked = rank_jobs(profile, jobs)
    assert ranked[0][1].fit == ranked[1][1].fit == 0.4 and ranked[0][0].id == 2  # same capped fit, the better raw score first
