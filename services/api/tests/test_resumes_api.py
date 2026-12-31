"""Resume library: list, upload cap, rename, primary, replace, re-parse and delete. Synthetic resumes only."""
from __future__ import annotations
import logging
from pathlib import Path
import pytest
from doc_helpers import make_document
from resume_files import GOOD_CV, docx_bytes, pdf_bytes
from seeker_helpers import make_job, make_resume
from app.models import AgentApplyPack, AgentShortlistItem, JobRecommendation, ResumeDocument, ResumeProfile, RewriteSuggestion
from app.services import profile_overview
from app.services import resume_library as library
from app.services.resume_source import load_source_content
TXT = ("cv.txt", GOOD_CV.encode(), "text/plain")
OTHER_CV = "Sam Placeholder\nsam.placeholder@example.test\nKey skills\nJava, Spring, Oracle\nWork experience\nJava Developer, Sample Co\nJan 2015 - Present\n- Built Java services\n"
def upload(client, headers, name="cv.txt", content=GOOD_CV.encode(), ctype="text/plain", path="/resumes"):  # type: ignore[no-untyped-def]
    return client.post(path, files={"file": (name, content, ctype)}, headers=headers)
def seeker(make_user, auth_headers):  # type: ignore[no-untyped-def]
    user = make_user("job_seeker")
    return user, auth_headers(user)
def test_auth_and_empty_state(raw_client, make_user, auth_headers) -> None:  # type: ignore[no-untyped-def]
    assert raw_client.get("/resumes").status_code == 401
    assert raw_client.get("/resumes", headers=auth_headers(make_user("recruiter"))).status_code == 403
    _, headers = seeker(make_user, auth_headers)
    body = raw_client.get("/resumes", headers=headers).json()
    assert body["items"] == [] and body["max_resumes"] == library.MAX_RESUMES == 5
def test_list_flags_the_primary_and_never_returns_text(raw_client, make_user, auth_headers) -> None:  # type: ignore[no-untyped-def]
    _, headers = seeker(make_user, auth_headers)
    first = upload(raw_client, headers)
    second = upload(raw_client, headers, name="second.txt", content=OTHER_CV.encode())
    assert first.status_code == second.status_code == 201
    assert first.json()["is_primary"] is True and second.json()["is_primary"] is False
    items = raw_client.get("/resumes", headers=headers).json()["items"]
    assert [i["id"] for i in items] == [first.json()["id"], second.json()["id"]]
    assert [i["is_primary"] for i in items] == [True, False]
    assert items[0]["display_name"] == "cv.txt" and items[0]["skill_count"] > 0 and items[0]["top_titles"]
    assert items[0]["file_checks"]["file_type"] == "txt"
    assert "alex.example@example.test" not in str(items) and "extracted_text" not in str(items)
    assert "extracted_text" not in raw_client.get(f"/resumes/{first.json()['id']}", headers=headers).json()
def test_file_checks_hold_booleans_and_counts_only(raw_client, make_user, auth_headers) -> None:  # type: ignore[no-untyped-def]
    _, headers = seeker(make_user, auth_headers)
    body = upload(raw_client, headers, "cv.pdf", pdf_bytes(), "application/pdf").json()
    checks = body["file_checks"]
    assert checks["file_type"] == "pdf" and checks["page_count"] == 1
    assert all(isinstance(v, (bool, int, str)) for v in checks.values())
    assert "Alex" not in str(checks)
def test_upload_cap_returns_409_on_both_routes(raw_client, make_user, auth_headers) -> None:  # type: ignore[no-untyped-def]
    _, headers = seeker(make_user, auth_headers)
    for _ in range(library.MAX_RESUMES):
        assert upload(raw_client, headers).status_code == 201
    for path in ("/resumes", "/resume/analyse"):
        response = upload(raw_client, headers, path=path)
        assert response.status_code == 409 and "Delete one" in response.json()["detail"]
    assert len(raw_client.get("/resumes", headers=headers).json()["items"]) == 5
def test_upload_errors_keep_their_status_codes(raw_client, make_user, auth_headers) -> None:  # type: ignore[no-untyped-def]
    _, headers = seeker(make_user, auth_headers)
    assert upload(raw_client, headers, "cv.exe", b"x", "application/octet-stream").status_code == 415
    assert upload(raw_client, headers, "cv.pdf", b"not a pdf", "application/pdf").status_code == 415
    assert upload(raw_client, headers, "cv.txt", b"   ", "text/plain").status_code == 400
def test_legacy_analyse_makes_first_resume_primary_only(raw_client, make_user, auth_headers) -> None:  # type: ignore[no-untyped-def]
    _, headers = seeker(make_user, auth_headers)
    first = upload(raw_client, headers, path="/resume/analyse").json()["profile"]["id"]
    upload(raw_client, headers, content=OTHER_CV.encode(), path="/resume/analyse")
    items = raw_client.get("/resumes", headers=headers).json()["items"]
    assert items[0]["id"] == first and items[0]["is_primary"] is True and items[1]["is_primary"] is False
def test_rename_and_clear_label(raw_client, make_user, auth_headers) -> None:  # type: ignore[no-untyped-def]
    _, headers = seeker(make_user, auth_headers)
    rid = upload(raw_client, headers).json()["id"]
    body = raw_client.patch(f"/resumes/{rid}", json={"label": "  Platform CV "}, headers=headers).json()
    assert body["label"] == "Platform CV" and body["display_name"] == "Platform CV"
    assert raw_client.patch(f"/resumes/{rid}", json={"label": None}, headers=headers).json()["display_name"] == "cv.txt"
    assert raw_client.patch(f"/resumes/{rid}", json={"is_primary": False}, headers=headers).status_code == 422
def test_set_primary_switches_every_feature(raw_client, make_user, auth_headers, db_session) -> None:  # type: ignore[no-untyped-def]
    user, headers = seeker(make_user, auth_headers)
    first = upload(raw_client, headers).json()["id"]
    second = upload(raw_client, headers, content=OTHER_CV.encode()).json()["id"]
    assert raw_client.post("/resume/ats-check", headers=headers).json()["resume_profile_id"] == first
    assert library.get_active_resume(db_session, user).id == first
    body = raw_client.patch(f"/resumes/{second}", json={"is_primary": True}, headers=headers).json()
    assert body["is_primary"] is True
    assert raw_client.post("/resume/ats-check", headers=headers).json()["resume_profile_id"] == second
    assert library.get_active_resume(db_session, user).id == second
    db_session.expire_all()
    assert [r.is_primary for r in library.list_resumes(db_session, user)] == [True, False]
    content, _ = load_source_content(db_session, user)
    assert "Java" in str(content.get("skills"))
    items = raw_client.get("/resumes", headers=headers).json()["items"]
    assert items[0]["id"] == second and items[0]["is_primary"] is True
def test_base_cv_follows_the_active_resume(db_session, make_user) -> None:  # type: ignore[no-untyped-def]
    user = make_user("job_seeker")
    old = make_resume(db_session, user, skills=("Python",))
    old.is_primary = True
    make_document(db_session, user, profile=old)
    newer = make_resume(db_session, user, skills=("Java",))
    db_session.commit()
    assert library.get_active_resume(db_session, user).id == old.id
    library.set_primary(db_session, user, newer)
    content, _ = load_source_content(db_session, user)
    assert "Java" in content["skills"] and "Docker" not in content["skills"]
def test_replace_keeps_id_and_label_and_refreshes_skills(raw_client, make_user, auth_headers, db_session) -> None:  # type: ignore[no-untyped-def]
    user, headers = seeker(make_user, auth_headers)
    rid = upload(raw_client, headers).json()["id"]
    raw_client.patch(f"/resumes/{rid}", json={"label": "Main"}, headers=headers)
    before = raw_client.get(f"/resumes/{rid}", headers=headers).json()
    profile = db_session.get(ResumeProfile, rid)
    make_document(db_session, user, profile=profile)
    response = raw_client.put(f"/resumes/{rid}/file", files={"file": ("new.docx", docx_bytes(OTHER_CV), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")}, headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert body["id"] == rid and body["label"] == "Main" and body["is_primary"] is True
    assert body["original_filename"] == "new.docx" and body["file_checks"]["file_type"] == "docx"
    assert "Java" in body["extracted_skills"] and body["extracted_skills"] != before["extracted_skills"]
    db_session.expire_all()
    assert db_session.query(ResumeDocument).filter(ResumeDocument.resume_profile_id == rid).count() == 0
    assert raw_client.put(f"/resumes/{rid}/file", files={"file": ("x.exe", b"x", "application/octet-stream")}, headers=headers).status_code == 415
def test_reparse_uses_stored_text_without_a_file(raw_client, make_user, auth_headers, db_session) -> None:  # type: ignore[no-untyped-def]
    _, headers = seeker(make_user, auth_headers)
    rid = upload(raw_client, headers).json()["id"]
    profile = db_session.get(ResumeProfile, rid)
    profile.extracted_skills, profile.titles, profile.years_experience = [], [], None
    db_session.commit()
    body = raw_client.post(f"/resumes/{rid}/reparse", headers=headers).json()
    assert "Python" in body["extracted_skills"] and body["titles"] and body["skill_count"] == len(body["extracted_skills"])
    db_session.expire_all()
    assert "alex.example@example.test" in db_session.get(ResumeProfile, rid).extracted_text
def test_reparse_without_stored_text_is_409(raw_client, make_user, auth_headers, db_session) -> None:  # type: ignore[no-untyped-def]
    user, headers = seeker(make_user, auth_headers)
    profile = make_resume(db_session, user)
    profile.extracted_text = None
    db_session.commit()
    assert raw_client.post(f"/resumes/{profile.id}/reparse", headers=headers).status_code == 409
def _pack_for(db, user, job, document, text="Dear Hiring Team, I am Alex Example."):  # type: ignore[no-untyped-def]
    from datetime import date
    item = AgentShortlistItem(user_id=user.id, job_id=job.id, run_date=date(2026, 6, 10), status="pending")
    db.add(item)
    db.flush()
    letter = {"subject": "Application", "body": text, "mode": "rules", "guardrail": {"ok": True, "violations": []}}
    pack = AgentApplyPack(
        item_id=item.id, user_id=user.id, resume_document_id=document.id, cover_letter=letter, recruiter_email=dict(letter),
        screening_answers=[{"key": "current_employer", "label": "Employer", "answer": "Acme Synthetic Ltd", "needs_input": False, "source": "cv", "guardrail": {"ok": True}, "edited": True}],
        guardrail={"ok": True, "blocked": [], "needs_input": []},
    )
    db.add(pack)
    db.commit()
    return pack
def test_delete_removes_the_resume_and_everything_derived(raw_client, make_user, auth_headers, db_session, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    user, headers = seeker(make_user, auth_headers)
    first = make_resume(db_session, user)
    first.extracted_text = GOOD_CV
    second = make_resume(db_session, user, skills=("Java",))
    first.is_primary = True
    job = make_job(db_session)
    base = make_document(db_session, user, profile=first)
    tailored = make_document(db_session, user, kind="tailored", target_job_id=job.id, profile=first)
    kept = make_document(db_session, user, profile=second)
    db_session.add_all([RewriteSuggestion(user_id=user.id, document_id=base.id, path="summary", section="summary", before="b", after="a"), JobRecommendation(resume_profile_id=first.id, job_id=job.id)])
    pack = _pack_for(db_session, user, job, tailored)
    db_session.commit()
    first_id, base_id, tailored_id, kept_id, pack_id = first.id, base.id, tailored.id, kept.id, pack.id
    invalidated: list[str] = []
    real = profile_overview.invalidate
    monkeypatch.setattr(profile_overview, "invalidate", lambda uid: (invalidated.append(uid), real(uid)))

    def no_elasticsearch(*args, **kwargs):  # type: ignore[no-untyped-def]
        raise AssertionError("Elasticsearch must not be called when a resume is deleted")

    monkeypatch.setattr("elasticsearch.Elasticsearch.perform_request", no_elasticsearch)
    assert raw_client.delete(f"/resumes/{first_id}", headers=headers).status_code == 204
    db_session.expire_all()
    assert db_session.get(ResumeProfile, first_id) is None
    assert db_session.query(ResumeDocument).filter(ResumeDocument.id.in_([base_id, tailored_id])).count() == 0
    assert db_session.query(RewriteSuggestion).filter(RewriteSuggestion.document_id == base_id).count() == 0
    assert db_session.query(JobRecommendation).filter(JobRecommendation.resume_profile_id == first_id).count() == 0
    assert db_session.get(ResumeDocument, kept_id) is not None
    cleared = db_session.get(AgentApplyPack, pack_id)
    # the open pack is redrafted from the resume that became active, so nothing of the deleted one remains
    assert cleared.resume_document_id not in (base_id, tailored_id)
    assert not any(a["edited"] for a in cleared.screening_answers) and "Dear Hiring Team, I am Alex Example." not in str(cleared.cover_letter)
    assert next(a for a in cleared.screening_answers if a["key"] == "current_employer")["answer"] == "Acme Synthetic Ltd"  # from the kept base CV
    assert db_session.get(ResumeProfile, second.id).is_primary is True
    assert user.id in invalidated
    items = raw_client.get("/resumes", headers=headers).json()["items"]
    assert [i["id"] for i in items] == [second.id] and items[0]["is_primary"] is True
def test_deleting_a_non_active_resume_leaves_other_packs_alone(db_session, make_user) -> None:  # type: ignore[no-untyped-def]
    user = make_user("job_seeker")
    active = make_resume(db_session, user)
    active.is_primary = True
    other = make_resume(db_session, user, skills=("Java",))
    job = make_job(db_session)
    keep_doc = make_document(db_session, user, kind="tailored", target_job_id=job.id, profile=active)
    pack = _pack_for(db_session, user, job, keep_doc)
    library.delete_resume(db_session, user, other)
    db_session.refresh(pack)
    assert pack.resume_document_id == keep_doc.id and pack.cover_letter["body"].startswith("Dear")
    assert library.get_active_resume(db_session, user).id == active.id
def test_deleting_the_last_resume_leaves_none(raw_client, make_user, auth_headers, db_session) -> None:  # type: ignore[no-untyped-def]
    user, headers = seeker(make_user, auth_headers)
    rid = upload(raw_client, headers).json()["id"]
    assert raw_client.delete(f"/resumes/{rid}", headers=headers).status_code == 204
    assert raw_client.get("/resumes", headers=headers).json()["items"] == []
    assert raw_client.post("/resume/ats-check", headers=headers).status_code == 404
    assert library.get_active_resume(db_session, user) is None
def test_other_users_and_unknown_ids_are_404(raw_client, make_user, auth_headers, db_session) -> None:  # type: ignore[no-untyped-def]
    _, owner_headers = seeker(make_user, auth_headers)
    _, other_headers = seeker(make_user, auth_headers)
    rid = upload(raw_client, owner_headers).json()["id"]
    files = {"file": TXT}
    for method, path, kwargs in (
        ("get", f"/resumes/{rid}", {}),
        ("patch", f"/resumes/{rid}", {"json": {"label": "x"}}),
        ("put", f"/resumes/{rid}/file", {"files": files}),
        ("post", f"/resumes/{rid}/reparse", {}),
        ("delete", f"/resumes/{rid}", {}),
        ("delete", "/resumes/999999", {}),
        ("get", "/resumes/999999", {}),
    ):
        assert getattr(raw_client, method)(path, headers=other_headers, **kwargs).status_code == 404, (method, path)
    assert raw_client.get("/resumes", headers=other_headers).json()["items"] == []
    db_session.expire_all()
    assert db_session.get(ResumeProfile, rid) is not None
def test_logs_never_contain_resume_text_names_or_emails(raw_client, make_user, auth_headers, caplog) -> None:  # type: ignore[no-untyped-def]
    caplog.set_level(logging.DEBUG)
    user, headers = seeker(make_user, auth_headers)
    rid = upload(raw_client, headers).json()["id"]
    other = upload(raw_client, headers, content=OTHER_CV.encode()).json()["id"]
    raw_client.patch(f"/resumes/{other}", json={"label": "Secret Label Text", "is_primary": True}, headers=headers)
    raw_client.put(f"/resumes/{rid}/file", files={"file": ("n.txt", OTHER_CV.encode(), "text/plain")}, headers=headers)
    raw_client.post(f"/resumes/{rid}/reparse", headers=headers)
    raw_client.delete(f"/resumes/{other}", headers=headers)
    text = "\n".join(f"{r.getMessage()} {getattr(r, 'ecs', '')} {getattr(r, 'skillradar', '')}" for r in caplog.records)
    assert "resume library" in text
    for forbidden in ("Alex Example", "alex.example@example.test", "Sam Placeholder", "sam.placeholder", "Acme Synthetic", "Example Labs", "FastAPI services", "Secret Label", "07700 900123"):
        assert forbidden not in text
def test_no_candidate_search_document_is_built_from_resumes() -> None:
    source = (Path(__file__).parent.parent / "app" / "services" / "people_search.py").read_text()
    assert "ResumeProfile" not in source and "extracted_text" not in source
