from __future__ import annotations
import logging
import pytest
from resume_files import GOOD_CV, docx_bytes, pdf_bytes, zip_with_entries
from seeker_helpers import make_job, make_resume
from app.core.config import settings
from app.models import ResumeProfile
def _resume_with_text(db, user, text=GOOD_CV, **kwargs):  # type: ignore[no-untyped-def]
    profile = make_resume(db, user, **kwargs)
    profile.extracted_text = text
    db.commit()
    return profile
def _files(name, content, ctype):  # type: ignore[no-untyped-def]
    return {"file": (name, content, ctype)}
ROUTES = [("post", "/resume/ats-check"), ("post", "/resume/spellcheck"), ("get", "/resume/completeness")]
@pytest.mark.parametrize(("method", "path"), ROUTES)
def test_anonymous_401_and_recruiter_403(raw_client, make_user, auth_headers, method, path) -> None:  # type: ignore[no-untyped-def]
    recruiter = make_user("recruiter")
    kwargs = {"json": {"variant": "en-GB"}} if path.endswith("spellcheck") else {}
    assert getattr(raw_client, method)(path, **kwargs).status_code == 401
    assert getattr(raw_client, method)(path, headers=auth_headers(recruiter), **kwargs).status_code == 403
@pytest.mark.parametrize(("method", "path"), ROUTES)
def test_no_resume_404(raw_client, make_user, auth_headers, method, path) -> None:  # type: ignore[no-untyped-def]
    user = make_user("job_seeker")
    kwargs = {"json": {"variant": "en-GB"}} if path.endswith("spellcheck") else {}
    response = getattr(raw_client, method)(path, headers=auth_headers(user), **kwargs)
    assert response.status_code == 404 and response.json()["detail"] == "Resume profile not found"
def test_cross_user_resume_never_used(raw_client, make_user, auth_headers, db_session) -> None:  # type: ignore[no-untyped-def]
    owner, other = make_user("job_seeker"), make_user("job_seeker")
    _resume_with_text(db_session, owner, "Work experience\nI recieve teh colour.\n")
    _resume_with_text(db_session, other, GOOD_CV)
    mine = raw_client.post("/resume/spellcheck", json={"variant": "en-GB"}, headers=auth_headers(owner)).json()
    theirs = raw_client.post("/resume/spellcheck", json={"variant": "en-GB"}, headers=auth_headers(other)).json()
    assert {"teh", "recieve"} <= {i["word"] for i in mine["issues"]}
    assert theirs["counts"]["spelling"] == 0
    assert raw_client.get("/resume/completeness", headers=auth_headers(other)).json()["percent"] > raw_client.get("/resume/completeness", headers=auth_headers(owner)).json()["percent"]
    # A user without a resume cannot reach another user's one.
    third = make_user("job_seeker")
    assert raw_client.post("/resume/ats-check", headers=auth_headers(third)).status_code == 404
def test_latest_resume_is_used(raw_client, make_user, auth_headers, db_session) -> None:  # type: ignore[no-untyped-def]
    user = make_user("job_seeker")
    _resume_with_text(db_session, user, "old teh text")
    newest = _resume_with_text(db_session, user, GOOD_CV)
    body = raw_client.post("/resume/ats-check", headers=auth_headers(user)).json()
    assert body["resume_profile_id"] == newest.id
def test_ats_check_without_file(raw_client, make_user, auth_headers, db_session) -> None:  # type: ignore[no-untyped-def]
    user = make_user("job_seeker")
    _resume_with_text(db_session, user)
    response = raw_client.post("/resume/ats-check", headers=auth_headers(user))
    assert response.status_code == 200
    body = response.json()
    assert 0 <= body["score"] <= 100 and body["file_assessed"] is False and body["target"] is None
    statuses = {c["id"]: c["status"] for c in body["checks"]}
    assert statuses["text_extractable"] == statuses["file_type"] == statuses["formatting_risks"] == statuses["keyword_coverage"] == "not_assessed"
    assert body["score_basis"]["renormalised"] is True and "not the result of any real" in body["disclaimer"]
@pytest.mark.parametrize(
    ("name", "content", "ctype"),
    [("cv.pdf", pdf_bytes(), "application/pdf"), ("cv.docx", docx_bytes(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")],
)
def test_ats_check_with_file_and_job_target(raw_client, make_user, auth_headers, db_session, name, content, ctype) -> None:  # type: ignore[no-untyped-def]
    user = make_user("job_seeker")
    profile = _resume_with_text(db_session, user, "stored text only")
    job = make_job(db_session, skills=[("Python", True, True), ("Kafka", False, False)])
    before = db_session.query(ResumeProfile).count()
    response = raw_client.post("/resume/ats-check", headers=auth_headers(user), files=_files(name, content, ctype), data={"job_id": str(job.id), "variant": "en-US"})
    assert response.status_code == 200
    body = response.json()
    statuses = {c["id"]: c["status"] for c in body["checks"]}
    assert body["file_assessed"] is True and body["variant"] == "en-US" and body["resume_profile_id"] == profile.id
    assert statuses["text_extractable"] == "pass" and statuses["file_type"] == "pass" and statuses["keyword_coverage"] in {"pass", "warn", "fail"}
    assert body["score_basis"]["not_assessed"] == [] and body["target"] == {"kind": "job", "label": "Backend Engineer", "keyword_count": 2}
    assert [k["name"] for k in body["missing_keywords"]] == ["Kafka"] and body["matched_keywords"] == ["Python"]
    db_session.expire_all()
    assert db_session.query(ResumeProfile).count() == before and db_session.get(ResumeProfile, profile.id).extracted_text == "stored text only"
def test_ats_check_role_target(raw_client, make_user, auth_headers, db_session) -> None:  # type: ignore[no-untyped-def]
    user = make_user("job_seeker")
    _resume_with_text(db_session, user)
    make_job(db_session, source="greenhouse", skills=[("Python", True, True)])
    body = raw_client.post("/resume/ats-check", headers=auth_headers(user), data={"target_role": "Backend Engineering"}).json()
    assert body["target"]["kind"] == "role" and body["matched_keywords"] == ["Python"]
def test_ats_check_validation(raw_client, make_user, auth_headers, db_session) -> None:  # type: ignore[no-untyped-def]
    user = make_user("job_seeker")
    _resume_with_text(db_session, user)
    headers = auth_headers(user)
    assert raw_client.post("/resume/ats-check", headers=headers, data={"job_id": "999999"}).status_code == 404
    assert raw_client.post("/resume/ats-check", headers=headers, data={"target_role": "Astronaut"}).status_code == 422
    assert raw_client.post("/resume/ats-check", headers=headers, data={"variant": "fr-FR"}).status_code == 422
def test_ats_check_file_limits(raw_client, make_user, auth_headers, db_session, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    user = make_user("job_seeker")
    _resume_with_text(db_session, user)
    headers = auth_headers(user)
    assert raw_client.post("/resume/ats-check", headers=headers, files=_files("cv.png", b"\x89PNG", "image/png")).status_code == 415
    assert raw_client.post("/resume/ats-check", headers=headers, files=_files("cv.pdf", b"not a pdf", "application/pdf")).status_code == 415
    assert raw_client.post("/resume/ats-check", headers=headers, files=_files("cv.docx", zip_with_entries(1001), "application/octet-stream")).status_code == 415
    monkeypatch.setattr(settings, "resume_max_bytes", 100)
    assert raw_client.post("/resume/ats-check", headers=headers, files=_files("cv.pdf", pdf_bytes(), "application/pdf")).status_code == 413
def test_spellcheck_variants(raw_client, make_user, auth_headers, db_session) -> None:  # type: ignore[no-untyped-def]
    user = make_user("job_seeker")
    _resume_with_text(db_session, user, "Work experience\nBuilt colour tooling with Kubernetes.\n")
    gb = raw_client.post("/resume/spellcheck", json={"variant": "en-GB"}, headers=auth_headers(user)).json()
    us = raw_client.post("/resume/spellcheck", json={"variant": "en-US"}, headers=auth_headers(user)).json()
    assert gb["issue_count"] == 0 and [i["word"] for i in us["issues"]] == ["colour"] and us["counts"]["variant"] == 1
    assert raw_client.post("/resume/spellcheck", json={"variant": "xx"}, headers=auth_headers(user)).status_code == 422
def test_completeness(raw_client, make_user, auth_headers, db_session) -> None:  # type: ignore[no-untyped-def]
    user = make_user("job_seeker")
    _resume_with_text(db_session, user, GOOD_CV, skills=["Python", "FastAPI", "PostgreSQL", "Kubernetes", "Docker"])
    body = raw_client.get("/resume/completeness", headers=auth_headers(user)).json()
    assert body["percent"] == 100 and body["missing"] == []
    empty = make_user("job_seeker")
    _resume_with_text(db_session, empty, "nothing here", skills=[], target_roles=[])
    body = raw_client.get("/resume/completeness", headers=auth_headers(empty)).json()
    assert body["percent"] < 30 and "email" in body["missing"] and all(i["hint"] for i in body["items"] if not i["done"])
def test_logs_never_contain_resume_text(raw_client, make_user, auth_headers, db_session, caplog) -> None:  # type: ignore[no-untyped-def]
    user = make_user("job_seeker")
    secret = "Zebracorn Quillfeather"
    _resume_with_text(db_session, user, f"{secret}\nalex.secret@example.test\nWork experience\nBuilt things teh.\n")
    caplog.set_level(logging.DEBUG)
    raw_client.post("/resume/ats-check", headers=auth_headers(user), files=_files("cv.pdf", pdf_bytes(f"{secret}\n{GOOD_CV}"), "application/pdf"))
    raw_client.post("/resume/spellcheck", json={"variant": "en-GB"}, headers=auth_headers(user))
    logged = " ".join(f"{r.getMessage()} {getattr(r, 'ecs', '')}" for r in caplog.records)
    assert "ats check completed" in logged and "spellcheck completed" in logged
    for fragment in ("Zebracorn", "alex.secret", "Built things", "teh"):
        assert fragment not in logged
