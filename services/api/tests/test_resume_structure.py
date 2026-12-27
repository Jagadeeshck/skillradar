from __future__ import annotations
from resume_files import GOOD_CV
from app.services.resume_structure import heading_section, parse_resume_structure
def test_good_cv_structure() -> None:
    result = parse_resume_structure(GOOD_CV)
    assert result["contact"]["name"] == "Alex Example"
    assert result["contact"]["email"] == "alex.example@example.test"
    assert result["contact"]["phone"] == "07700 900123"
    assert result["contact"]["location"] == "Leeds, UK"
    assert result["sections"] == ["summary", "skills", "experience", "education"]
    assert result["summary"].startswith("Backend engineer")
    assert result["skills"][:3] == ["Python", "FastAPI", "PostgreSQL"]
    first, second = result["experience"]
    assert first["title"] == "Senior Backend Engineer" and first["employer"] == "Acme Synthetic Ltd"
    assert first["start"] == "Mar 2021" and first["end"] == "Present" and first["current"] is True
    assert len(first["bullets"]) == 3 and first["bullets"][0].startswith("Built FastAPI")
    assert second["start"] == "Jan 2018" and second["end"] == "Feb 2021" and second["current"] is False
    assert result["education"][0]["has_degree"] is True
def test_uk_heading_synonyms() -> None:
    for heading, section in [("Personal profile", "summary"), ("Employment history", "experience"), ("KEY SKILLS", "skills"), ("Education & Training:", "education"), ("Licences", "certifications")]:
        assert heading_section(heading) == section
    assert heading_section("Built things at Acme") is None
def test_odd_input_never_raises() -> None:
    for text in ("", "\n\n", "x" * 10000, "- - -\n2020 - \n@@@", "\x00\x01 Experience\n2019 –", None):
        result = parse_resume_structure(text)  # type: ignore[arg-type]
        assert set(result) >= {"contact", "experience", "education", "skills", "sections"}
def test_date_only_line_with_title_above() -> None:
    result = parse_resume_structure("Work experience\nData Engineer, Example Labs\n2019 - 2021\n- Built pipelines\n")
    entry = result["experience"][0]
    assert entry["title"] == "Data Engineer" and entry["start"] == "2019" and entry["end"] == "2021"
