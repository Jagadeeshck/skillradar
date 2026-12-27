from __future__ import annotations

import pytest

from app.services.classifier import classify_job


@pytest.mark.parametrize(
    ("title", "description", "expected_skills", "expected_role", "min_score", "max_score"),
    [
        (
            "Senior Search Platform Engineer",
            "Build Java services on Kubernetes with Elasticsearch clusters for relevance and search infrastructure.",
            {"Java", "Kubernetes", "Elasticsearch"},
            "Search Engineering",
            70,
            100,
        ),
        (
            "Go Backend Engineer",
            "Design backend APIs, microservices and distributed services using Golang, PostgreSQL and Docker.",
            {"Go", "PostgreSQL", "Docker"},
            "Backend Engineering",
            70,
            100,
        ),
        (
            "MLOps Engineer",
            "Own MLOps, model serving, model deployment and Python automation on Kubernetes for machine learning teams.",
            {"MLOps", "Machine Learning", "Python", "Kubernetes"},
            "AI/ML Engineering",
            75,
            100,
        ),
        (
            "Data Engineering Lead",
            "Lead data platform work with Spark, Databricks, Airflow, dbt, Kafka and SQL pipelines.",
            {"Spark", "Databricks", "Airflow", "dbt", "Kafka", "SQL"},
            "Data Engineering",
            85,
            100,
        ),
        (
            "Observability SRE",
            "Improve SRE practices, incident response, CI/CD and Kubernetes reliability on AWS with Terraform.",
            {"Kubernetes", "AWS", "Terraform", "CI/CD"},
            "Platform Engineering",
            75,
            100,
        ),
        (
            "Software Engineer",
            "Work with product managers to ship reliable features and improve code quality across the stack.",
            set(),
            "Software Engineering",
            30,
            45,
        ),
    ],
)
def test_classifier_role_patterns(
    title: str,
    description: str,
    expected_skills: set[str],
    expected_role: str,
    min_score: int,
    max_score: int,
) -> None:
    result = classify_job(title, description)

    skill_names = {skill.name for skill in result.skills}
    assert expected_skills.issubset(skill_names)
    assert result.role_family == expected_role
    assert min_score <= result.skillradar_score <= max_score
    assert all(skill.evidence_text for skill in result.skills)


def test_go_is_not_reported_for_the_english_word() -> None:
    skills = {skill.name for skill in classify_job("Account Executive", "We go the extra mile. Own go-to-market plans and ready to go.").skills}
    assert "Go" not in skills
