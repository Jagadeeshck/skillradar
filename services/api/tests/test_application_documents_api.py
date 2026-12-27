from __future__ import annotations
import io
import logging
import pytest
from docx import Document
from doc_helpers import make_document
from pypdf import PdfReader
from seeker_helpers import make_job, make_resume
from app.models import ApplicationDocument
from app.services import letters
PRE = "/applications"
ROUTES = [
    ("post", f"{PRE}/1/documents/cover_letter/generate"), ("get", f"{PRE}/1/documents"), ("patch", "/application-documents/1"),
    ("delete", "/application-documents/1"), ("get", "/application-documents/1/download?format=pdf"),
]
def _seeker(make_user, db):  # type: ignore[no-untyped-def]
    user = make_user("job_seeker")
    make_resume(db, user)
    make_document(db, user)
    return user
def _application(raw_client, headers, job):  # type: ignore[no-untyped-def]
    return raw_client.post("/applications", json={"job_id": job.id}, headers=headers).json()["id"]
def _job(db):  # type: ignore[no-untyped-def]
    return make_job(db, title="Platform Engineer", company="Globex Test Ltd", skills=[("Python", True, True), ("Kafka", False, True)])
@pytest.mark.parametrize(("method", "path"), ROUTES)
def test_anonymous_401_and_recruiter_403(raw_client, make_user, auth_headers, method, path) -> None:  # type: ignore[no-untyped-def]
    kwargs = {"json": {}} if method in {"post", "patch"} else {}
    assert getattr(raw_client, method)(path, **kwargs).status_code == 401
    assert getattr(raw_client, method)(path, headers=auth_headers(make_user("recruiter")), **kwargs).status_code == 403
def test_generate_edit_list_delete_happy_path(raw_client, make_user, auth_headers, db_session) -> None:  # type: ignore[no-untyped-def]
    user = _seeker(make_user, db_session)
    headers = auth_headers(user)
    app_id = _application(raw_client, headers, _job(db_session))
    created = raw_client.post(f"{PRE}/{app_id}/documents/cover_letter/generate", headers=headers)
    assert created.status_code == 201
    letter = created.json()
    assert letter["kind"] == "cover_letter" and letter["mode"] == "rules" and letter["guardrail"]["ok"]
    assert "Platform Engineer" in letter["subject"] and "Globex Test Ltd" in letter["body"] and "Kafka" not in letter["body"]
    email = raw_client.post(f"{PRE}/{app_id}/documents/recruiter_email/generate", json={"use_ai": False}, headers=headers)
    assert email.status_code == 201 and email.json()["kind"] == "recruiter_email"
    again = raw_client.post(f"{PRE}/{app_id}/documents/cover_letter/generate", headers=headers)
    assert again.status_code == 200 and again.json()["id"] == letter["id"]
    listing = raw_client.get(f"{PRE}/{app_id}/documents", headers=headers).json()
    assert [d["kind"] for d in listing] == ["cover_letter", "recruiter_email"]
    edited = raw_client.patch(f"/application-documents/{letter['id']}", json={"body": "Dear Hiring Team,\n\nI led the Initech rollout and I know Kafka.\n\nYours faithfully,\nAlex Example"}, headers=headers)
    assert edited.status_code == 200
    body = edited.json()
    assert body["mode"] == "edited" and "Initech" in body["body"]
    assert {f["value"] for f in body["flags"]} >= {"Initech", "Kafka"}
    clean = raw_client.patch(f"/application-documents/{letter['id']}", json={"subject": "My application for Platform Engineer"}, headers=headers).json()
    assert clean["flags"] and clean["subject"] == "My application for Platform Engineer"  # body is still the edited text
    assert raw_client.delete(f"/application-documents/{email.json()['id']}", headers=headers).status_code == 204
    assert [d["kind"] for d in raw_client.get(f"{PRE}/{app_id}/documents", headers=headers).json()] == ["cover_letter"]
def test_generate_needs_a_resume_and_a_known_kind(raw_client, make_user, auth_headers, db_session) -> None:  # type: ignore[no-untyped-def]
    user = make_user("job_seeker")
    headers = auth_headers(user)
    app_id = _application(raw_client, headers, _job(db_session))
    assert raw_client.post(f"{PRE}/{app_id}/documents/cover_letter/generate", headers=headers).status_code == 404
    make_document(db_session, user)
    assert raw_client.post(f"{PRE}/{app_id}/documents/poem/generate", headers=headers).status_code == 422
def test_template_guardrail_failure_returns_generic_500_and_logs_kinds_only(raw_client, make_user, auth_headers, db_session, monkeypatch, caplog) -> None:  # type: ignore[no-untyped-def]
    user = _seeker(make_user, db_session)
    headers = auth_headers(user)
    app_id = _application(raw_client, headers, _job(db_session))
    monkeypatch.setitem(letters._TEMPLATES, "cover_letter", lambda c: ("Application", "Dear Hiring Team,\n\nI led the Initech migration.\n\nYours faithfully,\nAlex Example"))
    with caplog.at_level(logging.INFO):
        response = raw_client.post(f"{PRE}/{app_id}/documents/cover_letter/generate", headers=headers)
    assert response.status_code == 500 and response.json() == {"detail": "Could not generate this document."}
    assert db_session.query(ApplicationDocument).count() == 0
    ecs = [str(getattr(r, "ecs", "")) for r in caplog.records if getattr(r, "ecs", {}).get("event.action") == "application_document.guardrail_failed"]
    assert ecs and "proper_noun" in ecs[0] and "Initech" not in ecs[0] and user.id not in ecs[0]
def test_download_docx_and_pdf_parse_back_with_safe_headers(raw_client, make_user, auth_headers, db_session) -> None:  # type: ignore[no-untyped-def]
    user = _seeker(make_user, db_session)
    headers = auth_headers(user)
    app_id = _application(raw_client, headers, _job(db_session))
    letter = raw_client.post(f"{PRE}/{app_id}/documents/cover_letter/generate", headers=headers).json()
    docx = raw_client.get(f"/application-documents/{letter['id']}/download?format=docx", headers=headers)
    assert docx.status_code == 200 and docx.headers["x-content-type-options"] == "nosniff" and docx.headers["cache-control"] == "no-store"
    assert docx.headers["content-disposition"] == f'attachment; filename="skillradar-cover-letter-{letter["id"]}.docx"'
    text = "\n".join(p.text for p in Document(io.BytesIO(docx.content)).paragraphs)
    assert "Dear Hiring Team," in text and "Globex Test Ltd" in text and "Alex Example" in text
    pdf = raw_client.get(f"/application-documents/{letter['id']}/download?format=pdf", headers=headers)
    assert pdf.status_code == 200 and pdf.headers["content-type"] == "application/pdf" and pdf.content.startswith(b"%PDF")
    pdf_text = " ".join(page.extract_text() for page in PdfReader(io.BytesIO(pdf.content)).pages)
    assert "Dear Hiring Team," in pdf_text and "Globex Test Ltd" in pdf_text
    assert raw_client.get(f"/application-documents/{letter['id']}/download?format=txt", headers=headers).status_code == 422
def test_email_cannot_be_downloaded(raw_client, make_user, auth_headers, db_session) -> None:  # type: ignore[no-untyped-def]
    user = _seeker(make_user, db_session)
    headers = auth_headers(user)
    app_id = _application(raw_client, headers, _job(db_session))
    email = raw_client.post(f"{PRE}/{app_id}/documents/recruiter_email/generate", headers=headers).json()
    assert raw_client.get(f"/application-documents/{email['id']}/download?format=pdf", headers=headers).status_code == 422
def test_cross_user_access_is_404(raw_client, make_user, auth_headers, db_session) -> None:  # type: ignore[no-untyped-def]
    owner, other = _seeker(make_user, db_session), _seeker(make_user, db_session)
    owner_headers, headers = auth_headers(owner), auth_headers(other)
    app_id = _application(raw_client, owner_headers, _job(db_session))
    doc_id = raw_client.post(f"{PRE}/{app_id}/documents/cover_letter/generate", headers=owner_headers).json()["id"]
    assert raw_client.post(f"{PRE}/{app_id}/documents/cover_letter/generate", headers=headers).status_code == 404
    assert raw_client.get(f"{PRE}/{app_id}/documents", headers=headers).status_code == 404
    assert raw_client.patch(f"/application-documents/{doc_id}", json={"subject": "x"}, headers=headers).status_code == 404
    assert raw_client.delete(f"/application-documents/{doc_id}", headers=headers).status_code == 404
    assert raw_client.get(f"/application-documents/{doc_id}/download?format=pdf", headers=headers).status_code == 404
    db_session.expire_all()
    assert db_session.get(ApplicationDocument, doc_id) is not None
def test_deleting_the_application_removes_its_documents(raw_client, make_user, auth_headers, db_session) -> None:  # type: ignore[no-untyped-def]
    user = _seeker(make_user, db_session)
    headers = auth_headers(user)
    app_id = _application(raw_client, headers, _job(db_session))
    raw_client.post(f"{PRE}/{app_id}/documents/cover_letter/generate", headers=headers)
    assert raw_client.delete(f"{PRE}/{app_id}", headers=headers).status_code == 204
    assert db_session.query(ApplicationDocument).count() == 0
