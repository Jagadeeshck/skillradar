"""Resume score and ATS score. Synthetic resumes only."""
from __future__ import annotations
import logging
import math
import pytest
from resume_files import GOOD_CV, docx_bytes
from seeker_helpers import make_job, make_resume
from app.models import AgentShortlistItem, JobApplication, ResumeProfile
from app.services import resume_scoring as scoring
from datetime import date
BARE = "Sam Placeholder\nI like computers.\n"
HUGE = (GOOD_CV + "\n") * 400
def upload(client, headers, content=GOOD_CV.encode(), name="cv.txt", ctype="text/plain"):  # type: ignore[no-untyped-def]
    response = client.post("/resumes", files={"file": (name, content, ctype)}, headers=headers)
    assert response.status_code == 201
    return response.json()
def seeker(make_user, auth_headers):  # type: ignore[no-untyped-def]
    user = make_user("job_seeker")
    return user, auth_headers(user)
def stored(db, user, text, file_checks=None, skills=("Python", "Kubernetes")):  # type: ignore[no-untyped-def]
    resume = make_resume(db, user, skills=skills)
    resume.extracted_text = text
    resume.file_checks = file_checks
    db.commit()
    return resume
def by_id(report):  # type: ignore[no-untyped-def]
    return {c["id"]: c for c in report["checks"]}
def test_scores_stay_between_0_and_100(db_session, make_user) -> None:  # type: ignore[no-untyped-def]
    user = make_user("job_seeker")
    make_job(db_session, skills=[("Python", True, True), ("Kubernetes", False, True)])
    for text in (BARE, GOOD_CV, HUGE, "x", "\n".join(f"- bullet {i}" for i in range(500))):
        for checks in (None, {"file_type": "pdf", "page_count": 9, "has_tables": True, "has_columns": True, "has_images": True, "has_text_boxes": True, "has_header_footer": True, "nonstandard_font_count": 4}):
            scores = scoring.compute_scores(db_session, user, stored(db_session, user, text, checks))
            assert scores is not None
            for key in ("resume_score", "ats_score"):
                assert isinstance(scores[key]["score"], int) and 0 <= scores[key]["score"] <= 100
                assert scores[key]["disclaimer"] == scoring.DISCLAIMER
    assert scoring.compute_scores(db_session, user, stored(db_session, user, "   ")) is None
def test_finish_handles_nan_all_pass_and_all_fail() -> None:
    def item(credit, status="pass"):  # type: ignore[no-untyped-def]
        return {"id": "x", "weight": 10, "credit": credit, "status": status}
    assert scoring.finish([item(math.nan, "fail"), item(math.inf)])["score"] in range(0, 101)
    assert scoring.finish([item(1.0), item(1.0)])["score"] == 100
    assert scoring.finish([item(0.0, "fail"), item(0.0, "fail")])["score"] == 0
    assert scoring.finish([item(None, "not_assessed")])["score"] == 0
    assert scoring.finish([item(5.0), item(-3.0, "fail")])["score"] == 50
def test_file_checks_null_is_not_assessed_and_renormalised(db_session, make_user) -> None:  # type: ignore[no-untyped-def]
    user = make_user("job_seeker")
    scores = scoring.compute_scores(db_session, user, stored(db_session, user, GOOD_CV, None))
    ats_checks, resume_checks = by_id(scores["ats_score"]), by_id(scores["resume_score"])
    for check_id in ("text_extractable", "file_type", "formatting_risks"):
        assert ats_checks[check_id]["status"] == "not_assessed" and ats_checks[check_id]["credit"] is None
    assert resume_checks["parseability"]["status"] == "not_assessed"
    assert "Upload" in resume_checks["parseability"]["detail"]
    assert "parseability" in scores["resume_score"]["not_assessed"]
    # the same text with a clean file adds credit for the file checks, so a not-assessed check never counts as a fail
    clean = {"file_type": "pdf", "page_count": 1, "has_tables": False, "has_columns": False, "has_images": False, "has_text_boxes": False, "has_header_footer": False, "nonstandard_font_count": 0}
    with_file = scoring.compute_scores(db_session, user, stored(db_session, user, GOOD_CV, clean))
    assert by_id(with_file["resume_score"])["parseability"]["status"] == "pass"
    assert scores["ats_score"]["score"] >= 80
def test_no_target_jobs_means_keywords_not_assessed(db_session, make_user) -> None:  # type: ignore[no-untyped-def]
    user = make_user("job_seeker")
    scores = scoring.compute_scores(db_session, user, stored(db_session, user, GOOD_CV))
    check = by_id(scores["resume_score"])["keyword_coverage"]
    assert check["status"] == "not_assessed" and check["credit"] is None and check["fix"] is None
def test_keyword_coverage_uses_only_the_chosen_jobs(db_session, make_user) -> None:  # type: ignore[no-untyped-def]
    user = make_user("job_seeker")
    chosen = make_job(db_session, "Chosen", skills=[("Python", True, True), ("Terraform", True, True)])
    make_job(db_session, "Other", skills=[("Haskell", True, True), ("Erlang", True, True), ("Elixir", True, True)])
    db_session.add(JobApplication(user_id=user.id, job_id=chosen.id, status="saved"))
    db_session.commit()
    resume = stored(db_session, user, "Python developer. Skills: Python.\n- Built things")
    check = by_id(scoring.compute_scores(db_session, user, resume)["resume_score"])["keyword_coverage"]
    assert check["detail"].startswith("1 of 2 keywords") and check["status"] == "warn"
    assert "Terraform" in check["fix"] and "Haskell" not in check["fix"] and "Haskell" not in check["detail"]
def test_shortlist_is_the_fallback_target_and_dismissed_items_are_ignored(db_session, make_user) -> None:  # type: ignore[no-untyped-def]
    user = make_user("job_seeker")
    picked = make_job(db_session, "Picked", skills=[("Scala", True, True)])
    dismissed = make_job(db_session, "Dismissed", skills=[("Haskell", True, True)])
    db_session.add_all([
        AgentShortlistItem(user_id=user.id, job_id=picked.id, run_date=date.today(), rank=1, status="pending"),
        AgentShortlistItem(user_id=user.id, job_id=dismissed.id, run_date=date.today(), rank=2, status="dismissed"),
    ])
    db_session.commit()
    check = by_id(scoring.compute_scores(db_session, user, stored(db_session, user, GOOD_CV))["resume_score"])["keyword_coverage"]
    assert check["detail"].startswith("0 of 1 keywords") and "Scala" in check["fix"] and "Haskell" not in str(check)
def test_quantified_achievements_counts_numerals(db_session, make_user) -> None:  # type: ignore[no-untyped-def]
    user = make_user("job_seeker")
    base = "Sam Placeholder\nExperience\nEngineer, Acme\nJan 2020 - Present\n"
    four_plain = base + "".join(f"- Built service number {w}\n" for w in ("alpha", "beta", "gamma", "delta"))
    mixed = base + "- Cut costs by 30%\n- Built service beta\n- Built service gamma\n- Built service delta\n- Built service epsilon\n"
    plain = by_id(scoring.compute_scores(db_session, user, stored(db_session, user, four_plain))["resume_score"])["quantified_achievements"]
    some = by_id(scoring.compute_scores(db_session, user, stored(db_session, user, mixed))["resume_score"])["quantified_achievements"]
    assert plain["detail"].startswith("0 of 4") and plain["status"] == "fail" and "Add a number to 2 bullets" in plain["fix"]
    assert some["detail"].startswith("1 of 5") and some["credit"] == 0.5 and "Add a number to 1 bullet " in some["fix"]
    good = by_id(scoring.compute_scores(db_session, user, stored(db_session, user, GOOD_CV))["resume_score"])["quantified_achievements"]
    assert good["status"] == "pass" and good["fix"] is None
def test_skills_coverage_uses_open_jobs_of_the_target_family(db_session, make_user) -> None:  # type: ignore[no-untyped-def]
    user = make_user("job_seeker")
    make_job(db_session, skills=[("Python", True, True), ("Kubernetes", True, True), ("Scala", True, True)])
    scores = scoring.compute_scores(db_session, user, stored(db_session, user, GOOD_CV))
    check = by_id(scores["resume_score"])["skills_coverage"]
    assert check["status"] == "warn" and check["detail"].startswith("2 of 3") and "Scala" in check["fix"]
def test_every_failing_or_warning_check_has_a_fix(db_session, make_user) -> None:  # type: ignore[no-untyped-def]
    user = make_user("job_seeker")
    make_job(db_session, skills=[("Terraform", True, True), ("Go", True, True)])
    bad = {"file_type": "txt", "page_count": 4, "has_tables": True, "has_columns": True, "has_images": True, "has_text_boxes": True, "has_header_footer": True, "nonstandard_font_count": 2}
    for text, checks in ((BARE, bad), (HUGE, bad), (GOOD_CV, None), ("Ana\nteh recieve wich\n" * 5, None)):
        scores = scoring.compute_scores(db_session, user, stored(db_session, user, text, checks))
        problems = 0
        for key in ("resume_score", "ats_score"):
            for check in scores[key]["checks"]:
                if check["status"] in ("warn", "fail"):
                    problems += 1
                    assert isinstance(check["fix"], str) and check["fix"].strip(), check["id"]
        assert problems or text == GOOD_CV
    assert problems >= 0
def test_weights_total_100() -> None:
    assert sum(scoring.WEIGHTS.values()) == 100
    assert set(scoring.WEIGHTS) == set(scoring.LABELS)
def test_scores_endpoint_ownership_and_shape(raw_client, make_user, auth_headers) -> None:  # type: ignore[no-untyped-def]
    _, headers = seeker(make_user, auth_headers)
    _, other = seeker(make_user, auth_headers)
    created = upload(raw_client, headers, docx_bytes(), "cv.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    body = raw_client.get(f"/resumes/{created['id']}/scores", headers=headers).json()
    assert body["resume_id"] == created["id"] and body["disclaimer"].startswith("Estimate from SkillRadar's own rule-based checks.")
    assert "not a score from a real ATS vendor" in body["disclaimer"]
    assert 0 <= body["resume_score"]["score"] <= 100 and 0 <= body["ats_score"]["score"] <= 100
    assert body["bands"] == {"resume": body["resume_score"]["band"], "ats": body["ats_score"]["band"]}
    assert {c["id"] for c in body["resume_score"]["checks"]} == set(scoring.WEIGHTS)
    assert by_id(body["ats_score"])["formatting_risks"]["status"] == "pass"
    assert raw_client.get(f"/resumes/{created['id']}/scores", headers=other).status_code == 404
    assert raw_client.get("/resumes/999999/scores", headers=headers).status_code == 404
    assert raw_client.get(f"/resumes/{created['id']}/scores").status_code == 401
def test_file_problems_lower_the_scores_through_the_api(raw_client, make_user, auth_headers) -> None:  # type: ignore[no-untyped-def]
    _, headers = seeker(make_user, auth_headers)
    clean = upload(raw_client, headers, docx_bytes(), "a.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    messy = upload(raw_client, headers, docx_bytes(table=True, image=True), "b.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    good = raw_client.get(f"/resumes/{clean['id']}/scores", headers=headers).json()
    bad = raw_client.get(f"/resumes/{messy['id']}/scores", headers=headers).json()
    assert bad["ats_score"]["score"] < good["ats_score"]["score"]
    risk = by_id(bad["ats_score"])["formatting_risks"]
    assert risk["status"] in ("warn", "fail") and "tables" in risk["fix"].lower()
def test_list_embeds_scores_and_no_resume_returns_200(raw_client, make_user, auth_headers) -> None:  # type: ignore[no-untyped-def]
    _, headers = seeker(make_user, auth_headers)
    assert raw_client.get("/resumes", headers=headers).json()["items"] == []
    created = upload(raw_client, headers)
    item = raw_client.get("/resumes", headers=headers).json()["items"][0]
    assert set(item["scores"]) == {"resume_score", "ats_score", "bands"}
    assert 0 <= item["scores"]["resume_score"] <= 100 and 0 <= item["scores"]["ats_score"] <= 100
    overview = raw_client.get("/profile/overview", headers=headers)
    assert overview.status_code == 200
    block = overview.json()["resume"]
    assert block["ats_score"] == item["scores"]["ats_score"] and block["resume_score"] == item["scores"]["resume_score"]
    assert created["id"] == item["id"]
def test_profile_overview_without_a_resume_has_no_scores(raw_client, make_user, auth_headers) -> None:  # type: ignore[no-untyped-def]
    _, headers = seeker(make_user, auth_headers)
    response = raw_client.get("/profile/overview", headers=headers)
    assert response.status_code == 200 and response.json()["resume"] is None
def test_no_model_configured_still_returns_rule_fixes(db_session, make_user, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr("app.ai.factory.get_llm_provider", lambda: None)
    user = make_user("job_seeker")
    scores = scoring.compute_scores(db_session, user, stored(db_session, user, BARE))
    failing = [c for c in scores["resume_score"]["checks"] if c["status"] == "fail"]
    assert failing and all(c["fix"] for c in failing)
def test_logs_never_contain_resume_text(raw_client, make_user, auth_headers, caplog) -> None:  # type: ignore[no-untyped-def]
    _, headers = seeker(make_user, auth_headers)
    created = upload(raw_client, headers)
    with caplog.at_level(logging.DEBUG):
        raw_client.get(f"/resumes/{created['id']}/scores", headers=headers)
        raw_client.get("/resumes", headers=headers)
        raw_client.get("/profile/overview", headers=headers)
    text = caplog.text + " ".join(str(getattr(r, "ecs", "")) for r in caplog.records)
    for secret in ("alex.example@example.test", "Alex Example", "Acme Synthetic", "07700 900123"):
        assert secret not in text
def test_stored_resume_row_unchanged_by_scoring(db_session, make_user) -> None:  # type: ignore[no-untyped-def]
    user = make_user("job_seeker")
    resume = stored(db_session, user, GOOD_CV)
    before = (resume.extracted_text, resume.file_checks, list(resume.extracted_skills))
    scoring.compute_scores(db_session, user, resume)
    db_session.refresh(resume)
    assert (resume.extracted_text, resume.file_checks, list(resume.extracted_skills)) == before
    assert db_session.query(ResumeProfile).count() >= 1
