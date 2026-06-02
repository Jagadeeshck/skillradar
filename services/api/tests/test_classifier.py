from app.services.classifier import classify_job


def test_classifier_extracts_skills_role_and_score() -> None:
    result = classify_job(
        "Senior Platform Engineer",
        "Required experience with Kubernetes, Terraform, AWS, Python, Docker, and CI/CD for production infrastructure.",
    )

    skill_names = {skill.name for skill in result.skills}
    assert {"Kubernetes", "Terraform", "AWS", "Python", "Docker", "CI/CD"}.issubset(skill_names)
    assert result.role_family == "Platform Engineering"
    assert result.skillradar_score >= 80
    assert any(skill.evidence_text for skill in result.skills)
