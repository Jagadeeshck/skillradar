from __future__ import annotations

import pytest

from app.services.classifier import classify_job, role_keyword_hit
from app.services.resume_parser import detect_target_roles, extract_resume_skills


def names(title: str, description: str) -> set[str]:
    return {skill.name for skill in classify_job(title, description).skills}


@pytest.mark.parametrize(
    ("title", "description", "expected"),
    [
        ("Engineer", "Experience with Go, Python and Kubernetes.", "Go"),
        ("Go developer", "Join our platform team.", "Go"),
        ("Engineer", "You will write Golang services.", "Go"),
        ("Engineer", "Backend in Go/Golang and Postgres.", "Go"),
        ("Engineer", "Proficient in Rust for systems work.", "Rust"),
        ("Engineer", "Skills: Swift, Kotlin.", "Swift"),
        ("Analyst", "Skills: R, Python, SQL.", "R"),
        ("Engineer", "Strong C programming background.", "C"),
        ("Engineer", "Knowledge of C/C++ and embedded systems.", "C"),
        ("Engineer", "Build services in C# and .NET.", "C#"),
        ("Engineer", "Hands-on Apache Spark and Kafka.", "Spark"),
        ("Engineer", "Spark jobs on a cluster.", "Spark"),
        ("Engineer", "Experience with React and TypeScript.", "React"),
        ("ML Engineer", "Ship models.", "Machine Learning"),
        ("Engineer", "Experience building RAG pipelines.", "LLM"),
    ],
)
def test_true_positives(title: str, description: str, expected: str) -> None:
    assert expected in names(title, description)


@pytest.mark.parametrize(
    ("description", "absent"),
    [
        ("We go the extra mile for customers.", "Go"),
        ("Own the go-to-market strategy.", "Go"),
        ("Go to market planning for new products.", "Go"),
        ("Be ready to go on day one.", "Go"),
        ("The release is ready to Go live. Experience with Python.", "Go"),
        ("You will react to incidents quickly.", "React"),
        ("React to incidents with Python tooling.", "React"),
        ("We want people who spark joy.", "Spark"),
        ("Spark joy in Python teams.", "Spark"),
        ("Join our R&D group.", "R"),
        ("Report to the C-level and use Python.", "C"),
        ("Swift response times and Python.", "Swift"),
        ("Treat rust and corrosion on steel structures.", "Rust"),
        ("Keep the rust off.", "Rust"),
        ("We are a good company, years ago we began.", "Go"),
        ("RAG status reporting for programme managers.", "LLM"),
    ],
)
def test_false_positives(description: str, absent: str) -> None:
    assert absent not in names("Account Manager", description)


def test_unambiguous_aliases_match_anywhere() -> None:
    found = names("Engineer", "golang, pyspark, apache spark, rustlang, swiftui, rstudio and tidyverse are all fine.")
    assert {"Go", "Spark", "Rust", "Swift", "R"} <= found


def test_lowercase_ambiguous_words_never_match() -> None:
    assert names("Engineer", "we go, react, spark and swift with python and kubernetes") == {"Python", "Kubernetes"}


def test_role_rules_use_word_boundaries() -> None:
    assert not role_keyword_hit("go", "A good company ago")
    assert not role_keyword_hit("api", "rapid growth")
    assert role_keyword_hit("api", "Design APIs")
    assert role_keyword_hit("go", "Experience with Go and Python")
    assert classify_job("Account Manager", "A good sales role, years ago.").role_family == "Software Engineering"


def test_resume_extraction_agrees_with_job_extraction() -> None:
    resume = "Skills: Go, Python, Docker.\nI like to go hiking and go the extra mile."
    assert {s.name for s in extract_resume_skills(resume)} >= {"Go", "Python", "Docker"}
    assert "Go" not in {s.name for s in extract_resume_skills("I go to the gym and love to go on walks. Python.")}
    assert "Backend Engineering" not in detect_target_roles("I go home early. A good day.", [])
    assert "Backend Engineering" in detect_target_roles("Backend developer using Go.", ["Go"])


def _resume(summary: str, bullets: str, skills: str) -> str:
    return (
        "ALEX EXAMPLE\nLondon, UK | alex@example.invalid\n\nSUMMARY\n" + summary + "\n\nEXPERIENCE\nSenior Engineer, Acme Synthetic Ltd (2019 - Present)\n"
        + bullets + "\n\nSKILLS\n" + skills + "\n\nEDUCATION\nBSc Computer Science, Example University, 2015\n"
    )


@pytest.mark.parametrize(
    ("summary", "bullets", "skills"),
    [
        ("Product-minded engineer who owns the go-to-market launch checklist.", "- Led the go to market plan for a new product.\n- Let's go live on Friday with the team.", "Python, SQL, Docker"),
        ("Go to market support for engineering teams.", "- Ready to go when the release train leaves.\n- We go the extra mile for customers.", "Python, Kubernetes"),
        ("SUMMARY OF EXPERIENCE: I like to go hiking.", "- Planned the go-to strategy for onboarding.", "Excel, Python"),
    ],
)
def test_resume_go_false_positives_in_realistic_resumes(summary: str, bullets: str, skills: str) -> None:
    text = _resume(summary, bullets, skills)
    assert "Go" not in {s.name for s in extract_resume_skills(text)}
    assert "Go" not in names("Engineer", text)


@pytest.mark.parametrize(
    ("summary", "bullets", "skills"),
    [
        ("Backend engineer.", "- Built payment services in Go and Python.", "Docker"),
        ("Go developer with five years of experience.", "- Shipped APIs.", "Docker"),
        ("Backend engineer.", "- Wrote services.", "Go, Python, Docker"),
        ("Backend engineer.", "- Wrote services.", "Golang, Python"),
        ("Backend engineer.", "- Wrote services.", "Go (Golang), Kubernetes"),
        ("Backend engineer.", "- Wrote services.", "LANGUAGES: Go / Python / SQL"),
        ("Backend engineer.", "- Go microservices on Kubernetes.", "Docker"),
        ("Backend engineer.", "- Wrote services.", "PROGRAMMING LANGUAGES\nGo, Rust, Python"),
    ],
)
def test_resume_go_true_positives_in_realistic_resumes(summary: str, bullets: str, skills: str) -> None:
    text = _resume(summary, bullets, skills)
    assert "Go" in {s.name for s in extract_resume_skills(text)}
    assert "Go" in names("Engineer", text)
