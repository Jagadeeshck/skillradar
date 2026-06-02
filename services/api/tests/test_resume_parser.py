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
