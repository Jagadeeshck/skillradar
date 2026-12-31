"""Experience profile: dated roles, merged years, recency, per-skill years, role families and seniority. Synthetic text only."""
from __future__ import annotations

from datetime import date

import pytest

from app.services.context_common import recency_weight
from app.services.experience_profile import build_experience_profile

TODAY = date(2026, 6, 1)


def resume(*roles: tuple[str, str, str, list[str]], skills: str = "Python, Elasticsearch") -> str:
    body = []
    for title, employer, dates, bullets in roles:
        body += [title, employer, dates, *[f"- {b}" for b in bullets]]
    return "Experience\n" + "\n".join(body) + f"\nSkills\n{skills}\n"


ES_ROLE = ("Senior Elasticsearch Engineer", "Quillon Data", "Jan 2022 - Present", ["Ran Elasticsearch clusters and tuned relevance with Query DSL.", "Built Kibana dashboards for observability."])
OLD_FRONTEND = ("Frontend Developer", "Pixelmill Agency", "Jan 2012 - Dec 2015", ["Built React and JavaScript interfaces."])


def test_dates_months_and_total_years_merge_overlap():
    text = resume(
        ("Backend Engineer", "A Ltd", "Jan 2018 - Dec 2020", ["Wrote Python services."]),
        ("Backend Engineer", "B Ltd", "Jan 2020 - Dec 2021", ["Wrote Python services."]),
    )
    profile = build_experience_profile(text, TODAY)
    assert [r.months for r in profile.roles] == [35, 23]
    assert profile.total_years == pytest.approx(3.9, abs=0.1)  # 2018-01..2021-12 as month spans, the 2020 overlap counted once


def test_recency_weight_curve():
    assert recency_weight(0) == 1.0 and recency_weight(2) == 1.0
    assert recency_weight(6) == pytest.approx(0.5)
    assert recency_weight(40) == 0.25


def test_per_skill_years_last_used_and_recency_weighting():
    profile = build_experience_profile(resume(ES_ROLE, OLD_FRONTEND, skills="Elasticsearch, React, Python"), TODAY)
    es, react = profile.skills["Elasticsearch"], profile.skills["React"]
    assert es.years == pytest.approx(4.4, abs=0.2) and es.in_current_role and es.weighted_years == es.years
    assert react.years == pytest.approx(4.0, abs=0.1) and not react.in_current_role and react.last_used == 2015 * 12 + 11
    assert react.weighted_years < react.years * 0.4  # a decade old: near the floor weight
    assert "Python" in profile.listed and "Python" not in profile.skills  # listed only, no role evidence


def test_families_primary_secondary_and_old_role_counts_less():
    profile = build_experience_profile(resume(ES_ROLE, OLD_FRONTEND), TODAY)
    assert profile.primary_family == "search-engineer"
    assert profile.family_years["search-engineer"] == pytest.approx(4.4, abs=0.2)
    assert "frontend-engineer" not in profile.secondary_families  # old, low-weight evidence stays below the secondary threshold


def test_seniority_from_title_wins_over_years():
    junior_title = resume(("Junior Python Developer", "A Ltd", "Jan 2012 - Present", ["Wrote Python services."]))
    assert build_experience_profile(junior_title, TODAY).level == 2
    no_marker = resume(("Backend Engineer", "A Ltd", "Jan 2016 - Present", ["Wrote Python services."]))
    profile = build_experience_profile(no_marker, TODAY)
    assert profile.level == 4 and profile.level_basis == "years"
    manager = build_experience_profile(resume(("Engineering Manager", "A Ltd", "Jan 2020 - Present", ["Managed a team of 8 engineers."])), TODAY)
    assert (manager.track, manager.level) == ("mgmt", 5)


def test_resume_without_dated_roles_invents_no_years_or_level():
    profile = build_experience_profile("Skills: Python, Kubernetes, Elasticsearch, Terraform, Docker", TODAY)
    assert profile.roles == [] and profile.total_years is None and profile.level is None and profile.confidence == "low"
    assert {"Python", "Kubernetes"} <= set(profile.listed) and profile.skills == {}


def test_career_changer_relevant_years_exclude_unrelated_roles():
    text = resume(
        ("Teacher", "School", "Jan 2010 - Dec 2019", ["Taught maths to year 9 classes."]),
        ("Junior Python Developer", "B Ltd", "Jan 2024 - Present", ["Wrote Python services."]),
    )
    profile = build_experience_profile(text, TODAY)
    assert profile.total_years > 10 and profile.relevant_years < 3 and profile.level == 2


def test_domains_and_achievements_come_from_role_bullets():
    text = resume(("Senior Observability Engineer", "A Ltd", "Jan 2020 - Present", ["Cut alert noise by 40% with Grafana and Prometheus dashboards.", "Wrote runbooks."]))
    profile = build_experience_profile(text, TODAY)
    assert "observability" in profile.domains
    assert profile.achievements == ("Cut alert noise by 40% with Grafana and Prometheus dashboards.",)


def test_repr_and_fields_hold_no_resume_text():
    text = resume(("Senior Elasticsearch Engineer", "Quillon Data", "Jan 2022 - Present", ["Ran Elasticsearch clusters for Zebra Corp."]))
    profile = build_experience_profile(text, TODAY)
    shown = repr(profile)
    assert "Quillon" not in shown and "Zebra" not in shown and "Elasticsearch" not in shown and "roles=1" in shown
    assert not hasattr(profile, "extracted_text")


def test_odd_input_never_raises():
    for text in ("", "\n\n", "Experience\n- no header\n", "Jan 2030 - Jan 2020\nSenior Engineer"):
        build_experience_profile(text, TODAY)
