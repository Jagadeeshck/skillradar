from __future__ import annotations

import io
from datetime import date

import pytest
from docx import Document
from fastapi.testclient import TestClient
from fpdf import FPDF

from app.core.config import settings
from app.services.resume_parser import (
    BasicResumeParser,
    extract_education,
    extract_titles,
    extract_years_experience,
)

SYNTHETIC_RESUME = """Alex Example
Senior Backend Engineer
Acme Synthetic Corp, Jan 2016 - Present
Built FastAPI services on Kubernetes, Terraform and AWS with Python and PostgreSQL.
Data Engineer, Example Labs, 2012 - 2015
Bachelor of Science in Computer Science, Example University
"""


def _pdf_bytes(text: str) -> bytes:
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=11)
    for line in text.splitlines():
        pdf.cell(0, 6, line, new_x="LMARGIN", new_y="NEXT")
    return bytes(pdf.output())


def _docx_bytes(text: str) -> bytes:
    document = Document()
    for line in text.splitlines():
        document.add_paragraph(line)
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def test_rule_extractors_find_titles_years_and_education() -> None:
    assert "Senior Backend Engineer" in extract_titles(SYNTHETIC_RESUME)
    assert "Data Engineer" in extract_titles(SYNTHETIC_RESUME)
    years = extract_years_experience(SYNTHETIC_RESUME, today=date(2026, 1, 1))
    assert years is not None and 13 < years < 15  # 2012-2015 plus 2016-2026 as separate spans
    assert extract_education(SYNTHETIC_RESUME) == ["Bachelor of Science in Computer Science, Example University"]


def test_basic_parser_fills_new_fields_with_rules_marker() -> None:
    analysis = BasicResumeParser().analyse(SYNTHETIC_RESUME, "r.txt")
    assert analysis.parser == "rules"
    assert analysis.titles and analysis.education and analysis.years_experience
    assert 0 < analysis.confidence <= 1


def test_pdf_resume_is_parsed(client: TestClient) -> None:
    response = client.post("/resume/analyse", files={"file": ("resume.pdf", _pdf_bytes(SYNTHETIC_RESUME), "application/pdf")})
    assert response.status_code == 200
    body = response.json()
    assert {"Kubernetes", "Terraform", "AWS", "Python"}.issubset(set(body["extracted_skills"]))
    assert "Data Engineer" in body["titles"]
    assert body["parser"] == "rules"
    assert body["profile"]["years_experience"] is not None


def test_docx_resume_is_parsed(client: TestClient) -> None:
    mime = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    response = client.post("/resume/analyse", files={"file": ("resume.docx", _docx_bytes(SYNTHETIC_RESUME), mime)})
    assert response.status_code == 200
    body = response.json()
    assert "Kubernetes" in body["extracted_skills"]
    assert body["education"]


def test_oversized_upload_returns_413(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "resume_max_bytes", 1024)
    response = client.post("/resume/analyse", files={"file": ("big.txt", b"a" * 2048, "text/plain")})
    assert response.status_code == 413


def test_fake_pdf_and_docx_are_rejected_by_magic_bytes(client: TestClient) -> None:
    pdf = client.post("/resume/analyse", files={"file": ("x.pdf", b"plain text pretending", "application/pdf")})
    docx = client.post("/resume/analyse", files={"file": ("x.docx", b"plain text pretending", "application/octet-stream")})
    assert pdf.status_code == 415
    assert docx.status_code == 415
