from __future__ import annotations

import io
import logging

import pytest
from doc_helpers import make_document, sample_content
from docx import Document
from resume_files import GOOD_CV
from seeker_helpers import make_job, make_resume

from app.models import ResumeDocument, RewriteSuggestion
from app.services import rewrite

PREFIX = "/resume-documents"


def _seeker(make_user, db, text=GOOD_CV):  # type: ignore[no-untyped-def]
    user = make_user("job_seeker")
    profile = make_resume(db, user)
    profile.extracted_text = text
    db.commit()
    return user, profile


ROUTES = [
    ("post", f"{PREFIX}/from-profile"), ("get", PREFIX), ("get", f"{PREFIX}/1"), ("patch", f"{PREFIX}/1"), ("delete", f"{PREFIX}/1"),
    ("post", f"{PREFIX}/1/suggestions"), ("get", f"{PREFIX}/1/suggestions"), ("post", f"{PREFIX}/suggestions/1/accept"),
    ("post", f"{PREFIX}/suggestions/1/reject"), ("post", f"{PREFIX}/1/tailor"), ("get", f"{PREFIX}/1/download?format=pdf"),
]


@pytest.mark.parametrize(("method", "path"), ROUTES)
def test_anonymous_401_and_recruiter_403(raw_client, make_user, auth_headers, method, path) -> None:  # type: ignore[no-untyped-def]
    recruiter = make_user("recruiter")
    kwargs = {"json": {}} if method in {"post", "patch"} else {}
    assert getattr(raw_client, method)(path, **kwargs).status_code == 401
    assert getattr(raw_client, method)(path, headers=auth_headers(recruiter), **kwargs).status_code == 403


def test_from_profile_is_idempotent_and_structured(raw_client, make_user, auth_headers, db_session) -> None:  # type: ignore[no-untyped-def]
    user, profile = _seeker(make_user, db_session)
    first = raw_client.post(f"{PREFIX}/from-profile", headers=auth_headers(user))
    assert first.status_code == 201
    body = first.json()
    assert body["kind"] == "base" and body["resume_profile_id"] == profile.id and body["template"] == "ats-classic"
    assert body["content"]["contact"]["email"] == "alex.example@example.test"
    assert len(body["content"]["experience"]) == 2 and "Python" in body["content"]["skills"]
    second = raw_client.post(f"{PREFIX}/from-profile", headers=auth_headers(user))
    assert second.status_code == 200 and second.json()["id"] == body["id"]
    assert db_session.query(ResumeDocument).count() == 1
    assert [d["id"] for d in raw_client.get(PREFIX, headers=auth_headers(user)).json()] == [body["id"]]


def test_from_profile_without_resume_404(raw_client, make_user, auth_headers) -> None:  # type: ignore[no-untyped-def]
    assert raw_client.post(f"{PREFIX}/from-profile", headers=auth_headers(make_user("job_seeker"))).status_code == 404


def test_cross_user_access_is_404_everywhere(raw_client, make_user, auth_headers, db_session) -> None:  # type: ignore[no-untyped-def]
    owner, _ = _seeker(make_user, db_session)
    other, _ = _seeker(make_user, db_session)
    document = make_document(db_session, owner)
    job = make_job(db_session)
    owner_headers, headers = auth_headers(owner), auth_headers(other)
    created = raw_client.post(f"{PREFIX}/{document.id}/suggestions", json={}, headers=owner_headers).json()
    sid = created["suggestions"][0]["id"]
    doc_url = f"{PREFIX}/{document.id}"
    assert raw_client.get(doc_url, headers=headers).status_code == 404
    assert raw_client.patch(doc_url, json={"title": "x"}, headers=headers).status_code == 404
    assert raw_client.delete(doc_url, headers=headers).status_code == 404
    assert raw_client.post(f"{doc_url}/suggestions", json={}, headers=headers).status_code == 404
    assert raw_client.get(f"{doc_url}/suggestions", headers=headers).status_code == 404
    assert raw_client.post(f"{doc_url}/tailor", json={"job_id": job.id}, headers=headers).status_code == 404
    assert raw_client.get(f"{doc_url}/download?format=pdf", headers=headers).status_code == 404
    assert raw_client.get(f"{doc_url}/download?format=docx", headers=headers).status_code == 404
    assert raw_client.post(f"{PREFIX}/suggestions/{sid}/accept", headers=headers).status_code == 404
    assert raw_client.post(f"{PREFIX}/suggestions/{sid}/reject", headers=headers).status_code == 404
    assert raw_client.get(PREFIX, headers=headers).json() == []
    db_session.expire_all()
    assert db_session.get(ResumeDocument, document.id) is not None
    assert db_session.get(RewriteSuggestion, sid).status == "pending"


def test_accept_changes_only_stored_content_and_only_that_path(raw_client, make_user, auth_headers, db_session) -> None:  # type: ignore[no-untyped-def]
    user, _ = _seeker(make_user, db_session)
    document = make_document(db_session, user)
    headers = auth_headers(user)
    original = sample_content()
    result = raw_client.post(f"{PREFIX}/{document.id}/suggestions", json={}, headers=headers)
    assert result.status_code == 200
    suggestions = result.json()["suggestions"]
    chosen = next(s for s in suggestions if s["path"] == "experience.0.bullets.0")
    assert chosen["status"] == "pending" and chosen["mode"] == "rules" and chosen["reason"] and chosen["before"] != chosen["after"]
    accepted = raw_client.post(f"{PREFIX}/suggestions/{chosen['id']}/accept", headers=headers)
    assert accepted.status_code == 200
    assert accepted.json()["suggestion"]["status"] == "accepted"
    expected = rewrite.apply_at_path(original, chosen["path"], chosen["after"])
    assert accepted.json()["document"]["content"] == expected
    db_session.expire_all()
    assert db_session.get(ResumeDocument, document.id).content == expected
    assert raw_client.post(f"{PREFIX}/suggestions/{chosen['id']}/accept", headers=headers).status_code == 409
    assert raw_client.post(f"{PREFIX}/suggestions/{chosen['id']}/reject", headers=headers).status_code == 409


def test_reject_leaves_content_untouched(raw_client, make_user, auth_headers, db_session) -> None:  # type: ignore[no-untyped-def]
    user, _ = _seeker(make_user, db_session)
    document = make_document(db_session, user)
    headers = auth_headers(user)
    sid = raw_client.post(f"{PREFIX}/{document.id}/suggestions", json={}, headers=headers).json()["suggestions"][0]["id"]
    rejected = raw_client.post(f"{PREFIX}/suggestions/{sid}/reject", headers=headers)
    assert rejected.status_code == 200 and rejected.json()["status"] == "rejected"
    assert raw_client.post(f"{PREFIX}/suggestions/{sid}/accept", headers=headers).status_code == 409
    db_session.expire_all()
    assert db_session.get(ResumeDocument, document.id).content == sample_content()


def test_mutation_injected_fabrication_is_blocked_and_cannot_be_accepted(raw_client, make_user, auth_headers, db_session, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(rewrite, "rules_bullet", lambda text, ended, variant: ("Led the Initech migration to Kafka", ["injected"]))
    user, _ = _seeker(make_user, db_session)
    document = make_document(db_session, user)
    headers = auth_headers(user)
    suggestions = raw_client.post(f"{PREFIX}/{document.id}/suggestions", json={}, headers=headers).json()["suggestions"]
    blocked = [s for s in suggestions if s["path"].startswith("experience")]
    assert blocked and all(s["status"] == "blocked" and not s["guardrail"]["ok"] for s in blocked)
    assert {"Initech", "Kafka"} <= {v["value"] for v in blocked[0]["guardrail"]["violations"]}
    response = raw_client.post(f"{PREFIX}/suggestions/{blocked[0]['id']}/accept", headers=headers)
    assert response.status_code == 409
    db_session.expire_all()
    assert db_session.get(ResumeDocument, document.id).content == sample_content()


def test_accept_reruns_guardrail_on_a_tampered_pending_row(raw_client, make_user, auth_headers, db_session) -> None:  # type: ignore[no-untyped-def]
    user, _ = _seeker(make_user, db_session)
    document = make_document(db_session, user)
    row = RewriteSuggestion(
        user_id=user.id, document_id=document.id, path="experience.1.bullets.0", section="experience",
        before="Migrated 12 services to Kubernetes", after="Migrated 12 services to Kubernetes at Initech", reason="x", status="pending", guardrail={"ok": True, "violations": []},
    )
    db_session.add(row)
    db_session.commit()
    response = raw_client.post(f"{PREFIX}/suggestions/{row.id}/accept", headers=auth_headers(user))
    assert response.status_code == 409
    db_session.refresh(row)
    assert row.status == "blocked" and row.guardrail["ok"] is False


def test_stale_suggestion_cannot_be_accepted(raw_client, make_user, auth_headers, db_session) -> None:  # type: ignore[no-untyped-def]
    user, _ = _seeker(make_user, db_session)
    document = make_document(db_session, user)
    headers = auth_headers(user)
    chosen = next(s for s in raw_client.post(f"{PREFIX}/{document.id}/suggestions", json={}, headers=headers).json()["suggestions"] if s["path"] == "experience.0.bullets.0")
    content = sample_content()
    content["experience"][0]["bullets"][0] = "Ran the API platform"
    assert raw_client.patch(f"{PREFIX}/{document.id}", json={"content": content}, headers=headers).status_code == 200
    assert raw_client.post(f"{PREFIX}/suggestions/{chosen['id']}/accept", headers=headers).status_code == 409


def test_patch_flags_fabricated_edits_but_does_not_block(raw_client, make_user, auth_headers, db_session) -> None:  # type: ignore[no-untyped-def]
    user, _ = _seeker(make_user, db_session)
    document = make_document(db_session, user, content=None)
    headers = auth_headers(user)
    content = sample_content()
    content["experience"][0]["bullets"][0] = "Led the Initech migration"
    content["summary"] = "Backend engineer."
    response = raw_client.patch(f"{PREFIX}/{document.id}", json={"content": content, "title": "My CV"}, headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert body["title"] == "My CV" and body["content"]["experience"][0]["bullets"][0] == "Led the Initech migration"
    assert [f["path"] for f in body["flags"]] == ["experience.0.bullets.0"]
    assert body["flags"][0]["violations"][0]["value"] == "Initech"


def test_patch_validates_content(raw_client, make_user, auth_headers, db_session) -> None:  # type: ignore[no-untyped-def]
    user, _ = _seeker(make_user, db_session)
    document = make_document(db_session, user)
    response = raw_client.patch(f"{PREFIX}/{document.id}", json={"content": {"summary": "x" * 3000}}, headers=auth_headers(user))
    assert response.status_code == 422


def test_suggestions_for_target_job_and_role(raw_client, make_user, auth_headers, db_session) -> None:  # type: ignore[no-untyped-def]
    user, _ = _seeker(make_user, db_session)
    document = make_document(db_session, user)
    job = make_job(db_session, skills=[("Kubernetes", True, True), ("Go", True, True)])
    headers = auth_headers(user)
    body = raw_client.post(f"{PREFIX}/{document.id}/suggestions", json={"job_id": job.id}, headers=headers).json()
    skills = next(s for s in body["suggestions"] if s["path"] == "skills")
    assert skills["after"].split(", ")[0] == "Kubernetes" and sorted(skills["after"].split(", ")) == sorted(skills["before"].split(", "))
    assert raw_client.post(f"{PREFIX}/{document.id}/suggestions", json={"job_id": 99999}, headers=headers).status_code == 404
    assert raw_client.post(f"{PREFIX}/{document.id}/suggestions", json={"target_role": "Nonsense"}, headers=headers).status_code == 422
    assert raw_client.post(f"{PREFIX}/{document.id}/suggestions", json={"target_role": "Backend Engineering"}, headers=headers).status_code == 200


def test_regenerating_replaces_open_suggestions_and_keeps_decided_ones(raw_client, make_user, auth_headers, db_session) -> None:  # type: ignore[no-untyped-def]
    user, _ = _seeker(make_user, db_session)
    document = make_document(db_session, user)
    headers = auth_headers(user)
    first = raw_client.post(f"{PREFIX}/{document.id}/suggestions", json={}, headers=headers).json()["suggestions"]
    raw_client.post(f"{PREFIX}/suggestions/{first[0]['id']}/reject", headers=headers)
    second = raw_client.post(f"{PREFIX}/{document.id}/suggestions", json={}, headers=headers).json()["suggestions"]
    listed = raw_client.get(f"{PREFIX}/{document.id}/suggestions", headers=headers).json()
    assert len(listed) == len(second) + 1
    assert {s["status"] for s in listed} == {"pending", "rejected"}


class _FakeLLM:
    name = "fake"

    def __init__(self) -> None:
        self.prompts: list[str] = []

    def complete_json(self, prompt, schema):  # type: ignore[no-untyped-def]
        self.prompts.append(prompt)
        return {"text": "Mentored colleagues on FastAPI services"}


def test_use_ai_path_marks_mode_and_redacts_name(raw_client, make_user, auth_headers, db_session, monkeypatch, caplog) -> None:  # type: ignore[no-untyped-def]
    fake = _FakeLLM()
    monkeypatch.setattr("app.api.resume_documents.get_llm_provider", lambda: fake)
    monkeypatch.setattr("app.api.resume_documents.get_fallback_provider", lambda: None)
    user, _ = _seeker(make_user, db_session)
    content = sample_content()
    content["experience"][0]["bullets"][0] = "Mentored Alex Example on FastAPI services"
    document = make_document(db_session, user, content)
    with caplog.at_level(logging.INFO):
        body = raw_client.post(f"{PREFIX}/{document.id}/suggestions", json={"use_ai": True}, headers=auth_headers(user)).json()
    assert fake.prompts and any(s["mode"] == "ai" for s in body["suggestions"])
    assert not any("alex" in p.lower() for p in fake.prompts)
    for secret in ("Alex", "alex.example", "07700", "Initech", "FastAPI services"):
        assert secret not in caplog.text


def test_tailor_creates_then_replaces_one_version_per_job(raw_client, make_user, auth_headers, db_session) -> None:  # type: ignore[no-untyped-def]
    user, _ = _seeker(make_user, db_session)
    base = make_document(db_session, user)
    job = make_job(db_session, title="Platform Engineer", skills=[("Kubernetes", True, True)])
    other_job = make_job(db_session, title="Data Engineer", skills=[("Python", True, True)])
    headers = auth_headers(user)
    first = raw_client.post(f"{PREFIX}/{base.id}/tailor", json={"job_id": job.id}, headers=headers)
    assert first.status_code == 201
    tailored = first.json()
    assert tailored["kind"] == "tailored" and tailored["target_job_id"] == job.id and tailored["title"] == "Tailored for Platform Engineer"
    assert tailored["content"]["skills"][0] == "Kubernetes" and sorted(tailored["content"]["skills"]) == sorted(sample_content()["skills"])
    again = raw_client.post(f"{PREFIX}/{base.id}/tailor", json={"job_id": job.id}, headers=headers)
    assert again.status_code == 200 and again.json()["id"] == tailored["id"]
    second = raw_client.post(f"{PREFIX}/{base.id}/tailor", json={"job_id": other_job.id}, headers=headers)
    assert second.status_code == 201 and second.json()["id"] != tailored["id"]
    assert db_session.query(ResumeDocument).filter(ResumeDocument.user_id == user.id, ResumeDocument.target_job_id == job.id).count() == 1
    assert raw_client.post(f"{PREFIX}/{tailored['id']}/tailor", json={"job_id": job.id}, headers=headers).status_code == 422
    assert raw_client.post(f"{PREFIX}/{base.id}/tailor", json={"job_id": 99999}, headers=headers).status_code == 404
    assert base.content == sample_content()


def test_two_users_can_each_tailor_for_the_same_job(raw_client, make_user, auth_headers, db_session) -> None:  # type: ignore[no-untyped-def]
    job = make_job(db_session)
    for _ in range(2):
        user, _ = _seeker(make_user, db_session)
        base = make_document(db_session, user)
        assert raw_client.post(f"{PREFIX}/{base.id}/tailor", json={"job_id": job.id}, headers=auth_headers(user)).status_code == 201


@pytest.mark.parametrize(
    ("file_format", "media", "magic"),
    [
        ("docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", b"PK"),
        ("pdf", "application/pdf", b"%PDF"),
    ],
)
def test_download_headers_and_content(raw_client, make_user, auth_headers, db_session, file_format, media, magic) -> None:  # type: ignore[no-untyped-def]
    user, _ = _seeker(make_user, db_session)
    document = make_document(db_session, user)
    response = raw_client.get(f"{PREFIX}/{document.id}/download?format={file_format}", headers=auth_headers(user))
    assert response.status_code == 200
    assert response.headers["content-type"].startswith(media)
    assert response.headers["content-disposition"] == f'attachment; filename="skillradar-cv-{document.id}.{file_format}"'
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["cache-control"] == "no-store"
    assert response.content.startswith(magic)
    if file_format == "docx":
        assert any(p.text == "Work experience" for p in Document(io.BytesIO(response.content)).paragraphs)


def test_download_slug_never_contains_user_input(raw_client, make_user, auth_headers, db_session) -> None:  # type: ignore[no-untyped-def]
    user, _ = _seeker(make_user, db_session)
    content = sample_content()
    content["contact"]["name"] = 'Evil"; filename="x.exe\r\nSet-Cookie: a=b'
    document = make_document(db_session, user, content)
    document.title = 'evil"\r\nX-Injected: 1'
    db_session.commit()
    response = raw_client.get(f"{PREFIX}/{document.id}/download?format=pdf", headers=auth_headers(user))
    assert response.status_code == 200
    assert response.headers["content-disposition"] == f'attachment; filename="skillradar-cv-{document.id}.pdf"'
    assert "x-injected" not in response.headers and "set-cookie" not in response.headers


def test_download_rejects_unknown_format(raw_client, make_user, auth_headers, db_session) -> None:  # type: ignore[no-untyped-def]
    user, _ = _seeker(make_user, db_session)
    document = make_document(db_session, user)
    headers = auth_headers(user)
    assert raw_client.get(f"{PREFIX}/{document.id}/download?format=exe", headers=headers).status_code == 422
    assert raw_client.get(f"{PREFIX}/{document.id}/download", headers=headers).status_code == 422


def test_delete_removes_document_and_its_suggestions(raw_client, make_user, auth_headers, db_session) -> None:  # type: ignore[no-untyped-def]
    user, _ = _seeker(make_user, db_session)
    document = make_document(db_session, user)
    headers = auth_headers(user)
    raw_client.post(f"{PREFIX}/{document.id}/suggestions", json={}, headers=headers)
    assert db_session.query(RewriteSuggestion).count() > 0
    assert raw_client.delete(f"{PREFIX}/{document.id}", headers=headers).status_code == 204
    assert raw_client.get(f"{PREFIX}/{document.id}", headers=headers).status_code == 404
    db_session.expire_all()
    assert db_session.query(RewriteSuggestion).count() == 0
