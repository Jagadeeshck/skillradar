from __future__ import annotations

import json
import logging

from app.services.observability import emit_resume_analysed
from app.services.resume_parser import BasicResumeParser


def test_resume_parser_extracts_taxonomy_seniority_and_roles() -> None:
    resume_text = """
    Senior Platform Engineer with 7+ years building Kubernetes, Terraform, AWS,
    Python, Kafka, Airflow, Elasticsearch, and MLOps systems for production teams.
    Led DevOps and SRE incident response and observability improvements.
    """

    profile = BasicResumeParser().analyse(resume_text, "resume.txt")

    assert profile.seniority == "Senior"
    assert "Platform Engineering" in profile.target_roles
    assert "DevOps/SRE" in profile.target_roles
    assert {"Kubernetes", "Terraform", "AWS", "Python", "Kafka", "Airflow", "Elasticsearch", "MLOps"}.issubset(
        {skill.name for skill in profile.extracted_skills}
    )


def test_txt_resume_parsing_detects_seniority_skills_and_target_roles() -> None:
    resume_text = """
    Technical lead engineer for data platforms with 10+ years designing Spark and Databricks systems.
    Built Airflow orchestration, Kafka streaming, SQL warehouses, and Python services as a data engineer.
    Target roles: Data Engineering Lead or MLOps platform engineer.
    """

    profile = BasicResumeParser().analyse(resume_text, "lead-data-engineer.txt")

    assert profile.seniority == "Lead"
    assert {"Spark", "Databricks", "Airflow", "Kafka", "SQL", "Python", "MLOps"}.issubset(
        {skill.name for skill in profile.extracted_skills}
    )
    assert "Data Engineering" in profile.target_roles
    assert "MLOps/AI Platform" in profile.target_roles


def test_resume_observability_event_does_not_leak_raw_text(caplog) -> None:  # type: ignore[no-untyped-def]
    raw_resume = "Private resume text: Jane Candidate worked at SecretCorp with private phone 555-0100"
    caplog.set_level(logging.INFO, logger="skillradar.business")

    emit_resume_analysed(
        skills_count=3,
        resume_file_type="txt",
        resume_seniority="Senior",
        target_roles=["Data Engineering"],
        raw_resume_text=raw_resume,
        extracted_text=raw_resume,
        text=raw_resume,
    )

    rendered = "\n".join(record.getMessage() + json.dumps(getattr(record, "ecs", {}), default=str) for record in caplog.records)
    assert raw_resume not in rendered
    assert "skillradar.skills_count" in rendered
