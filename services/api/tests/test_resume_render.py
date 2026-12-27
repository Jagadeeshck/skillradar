from __future__ import annotations

import io
import re

import pytest
from doc_helpers import sample_content
from docx import Document
from pypdf import PdfReader

from app.services.ats import run_ats_check
from app.services.resume_inspect import inspect_file
from app.services.resume_parser import extract_text_from_bytes
from app.services.resume_render import date_range, normalise_date, render_docx, render_pdf
from app.services.resume_structure import parse_resume_structure
from app.services.spellcheck import check_text

DOCX_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
HEADINGS = ["Personal profile", "Key skills", "Work experience", "Education"]


def _content():  # type: ignore[no-untyped-def]
    content = sample_content()
    content["contact"]["name"] = "Łukasz Nowak"
    content["certifications"] = ["AWS Certified Developer"]
    return content


def _bullets(content):  # type: ignore[no-untyped-def]
    return [b for e in content["experience"] for b in e["bullets"]]


def _pdf_text(data: bytes) -> str:
    return "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(data)).pages)


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text)


def test_docx_structure_headings_bullets_no_tables() -> None:
    content = _content()
    document = Document(io.BytesIO(render_docx(content, "en-GB")))
    headings = [p.text for p in document.paragraphs if p.style.name == "Heading 1"]
    assert headings == HEADINGS + ["Certifications"]
    assert [p.text for p in document.paragraphs if p.style.name == "List Bullet"][: len(_bullets(content))] == _bullets(content)
    assert document.tables == [] and len(document.inline_shapes) == 0
    section = document.sections[0]
    assert round(section.page_width.cm, 1) == 21.0 and round(section.left_margin.cm, 1) == 2.0
    assert all(not p.text.strip() for p in (*section.header.paragraphs, *section.footer.paragraphs))
    assert document.paragraphs[0].text == "Łukasz Nowak"
    assert document.core_properties.language == "en-GB"


def test_pdf_text_has_every_heading_bullet_and_non_latin_name() -> None:
    content = _content()
    text = _norm(_pdf_text(render_pdf(content)))
    for heading in HEADINGS:
        assert heading.upper() in text
    for bullet in _bullets(content):
        assert _norm(bullet) in text
    assert "Łukasz Nowak" in text
    assert "Mar 2021 \u2013 Present" in text


@pytest.mark.parametrize("kind", ["docx", "pdf"])
def test_generated_file_passes_ats_checks(kind: str) -> None:
    content = _content()
    data = render_docx(content) if kind == "docx" else render_pdf(content)
    ctype = DOCX_TYPE if kind == "docx" else "application/pdf"
    text = extract_text_from_bytes(data, f"cv.{kind}", ctype)
    facts = inspect_file(data, kind)
    assert facts.tables == 0 and facts.columns == 1 and facts.images == 0 and facts.text_boxes == 0 and facts.header_footer_text == []
    assert facts.pages == 1 and facts.nonstandard_fonts == []
    structure = parse_resume_structure(text)
    assert {"summary", "skills", "experience", "education"} <= set(structure["sections"])
    assert structure["contact"]["email"] == "alex.example@example.test" and structure["contact"]["name"] == "Łukasz Nowak"
    assert [e["start"] for e in structure["experience"]] == ["Mar 2021", "Jan 2018"] and structure["experience"][0]["current"] is True
    result = run_ats_check(text, structure, facts, None, check_text(text, "en-GB", [], structure), "en-GB")
    checks = {c["id"]: c for c in result["checks"]}
    for check_id in ("text_extractable", "file_type", "formatting_risks"):
        assert checks[check_id]["credit"] * 100 >= 90, check_id
    assert checks["section_headings"]["credit"] >= 0.9 and checks["date_consistency"]["credit"] == 1.0


def test_empty_content_still_renders() -> None:
    assert render_docx({}).startswith(b"PK")
    assert render_pdf({}).startswith(b"%PDF")


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("March 2021", "Mar 2021"), ("03/2021", "Mar 2021"), ("Sept 2019", "Sep 2019"), ("2020", "2020"), ("current", "Present"), ("", ""), ("spring", "spring")],
)
def test_normalise_date(raw: str, expected: str) -> None:
    assert normalise_date(raw) == expected


def test_date_range_uses_en_dash_and_present() -> None:
    assert date_range({"start": "January 2018", "end": "02/2021", "current": False}) == "Jan 2018 \u2013 Feb 2021"
    assert date_range({"start": "Mar 2021", "end": "ignored", "current": True}) == "Mar 2021 \u2013 Present"
