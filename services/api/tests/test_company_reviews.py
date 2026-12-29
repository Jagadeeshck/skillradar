from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

import pytest
from company_helpers import REVIEW, add_job

from app.core.config import settings
from app.models import Company, CompanyReview, CompanyReviewReport, User
from app.services.reviews import RATING_FIELDS


@pytest.fixture
def company_id(db_session):
    add_job(db_session, "Elastic")
    return db_session.query(Company).one().id


def _post(client, company, user, auth_headers, **overrides):
    return client.post(f"/companies/{company}/reviews", json={**REVIEW, **overrides}, headers=auth_headers(user))


def _fill(client, make_user, auth_headers, company, count, **overrides):
    users = [make_user("job_seeker") for _ in range(count)]
    for user in users:
        assert _post(client, company, user, auth_headers, **overrides).status_code == 201
    return users


def _age(db, users, days=10):
    for user in users:
        db.query(User).filter(User.id == user.id).update({"created_at": datetime.now(UTC) - timedelta(days=days)})
    db.commit()


def _report(client, auth_headers, review, reporter, reason="spam"):
    return client.post(f"/company-reviews/{review.id}/report", json={"reason": reason}, headers=auth_headers(reporter))


def _walk(value):
    if isinstance(value, dict):
        for key, inner in value.items():
            yield key
            yield from _walk(inner)
    elif isinstance(value, list):
        for inner in value:
            yield from _walk(inner)
    else:
        yield value


def test_create_returns_own_review_and_public_view_is_anonymous(raw_client, make_user, auth_headers, company_id, caplog):
    user = make_user("job_seeker", email="person.one@example.test")
    with caplog.at_level(logging.INFO):
        response = _post(raw_client, company_id, user, auth_headers)
    assert response.status_code == 201
    mine = response.json()
    assert mine["status"] == "visible" and mine["relationship"] == "employed"
    assert user.id not in caplog.text and user.email not in caplog.text and "Supportive team" not in caplog.text
    assert any(getattr(record, "ecs", {}).get("event.action") == "company_review.created" for record in caplog.records)
    _fill(raw_client, make_user, auth_headers, company_id, 4)
    public = raw_client.get(f"/companies/{company_id}/reviews")
    assert public.status_code == 200
    body = public.json()
    assert body["summary"]["count"] == 5 and body["summary"]["thin"] is False
    assert len(body["items"]) == 5
    flat = [str(item) for item in _walk(body)]
    assert not any(user.id in text or "example.test" in text for text in flat)
    assert not ({"user_id", "email", "created_at", "reporter_user_id"} & set(_walk(body)))
    assert all(isinstance(item["id"], int) for item in body["items"])  # the review id (not the author's) lets readers report it


def test_thin_data_hides_aggregates_and_text(raw_client, make_user, auth_headers, company_id):
    _fill(raw_client, make_user, auth_headers, company_id, 4)
    body = raw_client.get(f"/companies/{company_id}/reviews").json()
    assert body == {"summary": {"count": 4, "thin": True, "overall": None, "ratings": None, "interview_count": None, "interview_rating": None, "relationships": None}, "items": []}
    listed = raw_client.get("/companies").json()
    assert listed[0]["reviews"]["thin"] is True and listed[0]["reviews"]["overall"] is None
    _fill(raw_client, make_user, auth_headers, company_id, 1)
    summary = raw_client.get(f"/companies/{company_id}/reviews").json()["summary"]
    assert summary["ratings"]["culture"] == 4.0 and summary["overall"] == 4.0 and summary["relationships"] == {"employed": 5}
    assert summary["interview_count"] is None


def test_one_review_per_company_per_year(raw_client, make_user, auth_headers, company_id):
    user = make_user("job_seeker")
    assert _post(raw_client, company_id, user, auth_headers).status_code == 201
    repeat = _post(raw_client, company_id, user, auth_headers)
    assert repeat.status_code == 409 and repeat.json()["detail"] == "already_reviewed_this_year"


def test_five_reviews_per_day_limit(raw_client, make_user, auth_headers, db_session):
    user = make_user("job_seeker")
    ids = []
    for index in range(6):
        add_job(db_session, f"Company {index}")
    ids = [company.id for company in db_session.query(Company).order_by(Company.id)]
    codes = [_post(raw_client, cid, user, auth_headers).status_code for cid in ids]
    assert codes == [201] * 5 + [429]
    assert raw_client.post(f"/companies/{ids[5]}/reviews", json=REVIEW, headers=auth_headers(make_user("job_seeker"))).status_code == 201


@pytest.mark.parametrize(
    "text",
    ["write me at someone@example.com", "call +44 20 7946 0958 now", "see https://example.org/x", "see www.example.co.uk", "ask @somebody", "visit glassdoor.com"],
)
@pytest.mark.parametrize("field", ["pros", "cons", "interview_notes"])
def test_contact_details_in_text_are_rejected(raw_client, make_user, auth_headers, company_id, field, text):
    response = _post(raw_client, company_id, make_user("job_seeker"), auth_headers, **{field: text})
    assert response.status_code == 422


def test_validation(raw_client, make_user, auth_headers, company_id):
    user = make_user("job_seeker")
    assert _post(raw_client, company_id, user, auth_headers, rating_culture=0).status_code == 422
    assert _post(raw_client, company_id, user, auth_headers, rating_growth=6).status_code == 422
    assert _post(raw_client, company_id, user, auth_headers, relationship="manager").status_code == 422
    assert _post(raw_client, company_id, user, auth_headers, pros="x" * 1001).status_code == 422
    assert _post(raw_client, 999999, user, auth_headers).status_code == 404
    assert _post(raw_client, company_id, user, auth_headers, pros="Fine 2024 year, 3 days and 12 people.").status_code == 201


def test_report_flow_auto_hides_at_three(raw_client, make_user, auth_headers, company_id, db_session):
    users = _fill(raw_client, make_user, auth_headers, company_id, 5)
    review = db_session.query(CompanyReview).filter(CompanyReview.user_id == users[0].id).one()
    assert raw_client.get(f"/companies/{company_id}/reviews").json()["summary"]["count"] == 5
    reporters = [make_user("job_seeker") for _ in range(3)]
    _age(db_session, reporters)
    url = f"/company-reviews/{review.id}/report"
    first = raw_client.post(url, json={"reason": "abusive"}, headers=auth_headers(reporters[0]))
    assert first.status_code == 201 and first.json() == {"reported": True}
    assert raw_client.post(url, json={"reason": "abusive"}, headers=auth_headers(reporters[0])).status_code == 409
    assert raw_client.post(url, json={"reason": "nonsense"}, headers=auth_headers(reporters[1])).status_code == 422
    raw_client.post(url, json={"reason": "spam"}, headers=auth_headers(reporters[1]))
    db_session.refresh(review)
    assert review.status == "visible"
    raw_client.post(url, json={"reason": "false"}, headers=auth_headers(reporters[2]))
    db_session.refresh(review)
    assert review.status == "pending" and review.report_count == 3
    body = raw_client.get(f"/companies/{company_id}/reviews").json()
    assert body["summary"]["count"] == 4 and body["summary"]["thin"] is True and body["items"] == []


def test_cannot_report_own_review_or_a_missing_one(raw_client, make_user, auth_headers, company_id, db_session):
    user = make_user("job_seeker")
    _post(raw_client, company_id, user, auth_headers)
    review = db_session.query(CompanyReview).one()
    assert raw_client.post(f"/company-reviews/{review.id}/report", json={"reason": "spam"}, headers=auth_headers(user)).status_code == 400
    assert raw_client.post("/company-reviews/999999/report", json={"reason": "spam"}, headers=auth_headers(user)).status_code == 404


def test_report_rate_limit(raw_client, make_user, auth_headers, company_id, db_session, monkeypatch):
    monkeypatch.setattr(settings, "review_max_reports_per_day", 2)
    users = _fill(raw_client, make_user, auth_headers, company_id, 3)
    reporter = make_user("recruiter")
    reviews = db_session.query(CompanyReview).order_by(CompanyReview.id).all()
    codes = [raw_client.post(f"/company-reviews/{r.id}/report", json={"reason": "spam"}, headers=auth_headers(reporter)).status_code for r in reviews]
    assert codes == [201, 201, 429]
    assert users


def test_admin_hide_and_unhide(raw_client, make_user, auth_headers, company_id, db_session):
    _fill(raw_client, make_user, auth_headers, company_id, 5)
    admin, seeker = auth_headers(make_user("admin")), auth_headers(make_user("job_seeker"))
    review = db_session.query(CompanyReview).order_by(CompanyReview.id).first()
    assert raw_client.post(f"/admin/company-reviews/{review.id}/hide", headers=seeker).status_code == 403
    hidden = raw_client.post(f"/admin/company-reviews/{review.id}/hide", headers=admin)
    assert hidden.status_code == 200 and hidden.json()["status"] == "hidden" and "user_id" not in hidden.json()
    assert raw_client.get(f"/companies/{company_id}/reviews").json()["summary"]["count"] == 4
    assert [item["id"] for item in raw_client.get("/admin/company-reviews?status=hidden", headers=admin).json()] == [review.id]
    assert raw_client.post(f"/company-reviews/{review.id}/report", json={"reason": "spam"}, headers=seeker).status_code == 404
    unhidden = raw_client.post(f"/admin/company-reviews/{review.id}/unhide", headers=admin)
    assert unhidden.json()["status"] == "visible" and unhidden.json()["report_count"] == 0
    assert raw_client.get(f"/companies/{company_id}/reviews").json()["summary"]["count"] == 5
    assert raw_client.post("/admin/company-reviews/999999/hide", headers=admin).status_code == 404


def test_mine_and_delete(raw_client, make_user, auth_headers, company_id):
    user = make_user("job_seeker")
    assert raw_client.get(f"/companies/{company_id}/reviews/mine", headers=auth_headers(user)).json() == []
    _post(raw_client, company_id, user, auth_headers)
    mine = raw_client.get(f"/companies/{company_id}/reviews/mine", headers=auth_headers(user)).json()
    assert len(mine) == 1 and mine[0]["pros"].startswith("Supportive")
    assert raw_client.delete(f"/companies/{company_id}/reviews/mine", headers=auth_headers(user)).status_code == 204
    assert raw_client.delete(f"/companies/{company_id}/reviews/mine", headers=auth_headers(user)).status_code == 404
    assert raw_client.get(f"/companies/{company_id}/reviews/mine", headers=auth_headers(user)).json() == []
    again = _post(raw_client, company_id, user, auth_headers)
    assert again.status_code == 409 and again.json()["detail"] == "already_reviewed_this_year"


def test_delete_scrubs_text_keeps_the_row_and_leaves_aggregates(raw_client, make_user, auth_headers, company_id, db_session):
    users = _fill(raw_client, make_user, auth_headers, company_id, 5)
    assert raw_client.get(f"/companies/{company_id}/reviews").json()["summary"]["count"] == 5
    assert raw_client.delete(f"/companies/{company_id}/reviews/mine", headers=auth_headers(users[0])).status_code == 204
    row = db_session.query(CompanyReview).filter(CompanyReview.user_id == users[0].id).one()
    assert row.status == "deleted" and row.pros is None and row.cons is None and row.interview_notes is None
    assert row.relationship is None and row.interview_rating is None and all(getattr(row, f) is None for f in RATING_FIELDS)
    assert row.user_id == users[0].id and row.company_id == company_id and row.period_year
    public = raw_client.get(f"/companies/{company_id}/reviews").json()
    assert public["summary"]["count"] == 4 and public["summary"]["thin"] is True and public["items"] == []
    admin = auth_headers(make_user("admin"))
    for status in ("pending", "hidden", "visible"):
        assert row.id not in [item["id"] for item in raw_client.get(f"/admin/company-reviews?status={status}", headers=admin).json()]
    assert raw_client.post(f"/admin/company-reviews/{row.id}/unhide", headers=admin).status_code == 404
    assert _report(raw_client, auth_headers, row, make_user("job_seeker")).status_code == 404


def test_deleted_reviews_still_count_toward_the_daily_cap(raw_client, make_user, auth_headers, db_session):
    user = make_user("job_seeker")
    for index in range(5):
        add_job(db_session, f"Company {index}")
    ids = [company.id for company in db_session.query(Company).order_by(Company.id)]
    for cid in ids:
        assert _post(raw_client, cid, user, auth_headers).status_code == 201
        assert raw_client.delete(f"/companies/{cid}/reviews/mine", headers=auth_headers(user)).status_code == 204
    add_job(db_session, "Company extra")
    extra = db_session.query(Company).order_by(Company.id.desc()).first().id
    assert _post(raw_client, extra, user, auth_headers).status_code == 429


def test_user_b_cannot_delete_or_see_user_a_review(raw_client, make_user, auth_headers, company_id, db_session):
    a, b = make_user("job_seeker"), make_user("job_seeker")
    assert _post(raw_client, company_id, a, auth_headers).status_code == 201
    assert raw_client.get(f"/companies/{company_id}/reviews/mine", headers=auth_headers(b)).json() == []
    assert raw_client.delete(f"/companies/{company_id}/reviews/mine", headers=auth_headers(b)).status_code == 404
    assert db_session.query(CompanyReview).one().status == "visible"


def test_reports_from_new_accounts_do_not_auto_hide(raw_client, make_user, auth_headers, company_id, db_session):
    users = _fill(raw_client, make_user, auth_headers, company_id, 5)
    review = db_session.query(CompanyReview).filter(CompanyReview.user_id == users[0].id).one()
    for reporter in [make_user("job_seeker") for _ in range(4)]:
        assert _report(raw_client, auth_headers, review, reporter).status_code == 201
    db_session.refresh(review)
    assert review.status == "visible" and review.report_count == 4
    assert db_session.query(CompanyReviewReport).filter(CompanyReviewReport.review_id == review.id).count() == 4


def test_qualified_reporters_move_a_review_to_pending_never_hidden(raw_client, make_user, auth_headers, company_id, db_session):
    users = _fill(raw_client, make_user, auth_headers, company_id, 5)
    review = db_session.query(CompanyReview).filter(CompanyReview.user_id == users[0].id).one()
    old = [make_user("job_seeker") for _ in range(3)]
    _age(db_session, old)
    young = make_user("job_seeker")
    _report(raw_client, auth_headers, review, young)
    _report(raw_client, auth_headers, review, old[0])
    _report(raw_client, auth_headers, review, old[1])
    db_session.refresh(review)
    assert review.status == "visible" and review.report_count == 3  # three reports but only two qualified
    _report(raw_client, auth_headers, review, old[2])
    db_session.refresh(review)
    assert review.status == "pending"
    admin = auth_headers(make_user("admin"))
    assert [item["id"] for item in raw_client.get("/admin/company-reviews?status=pending", headers=admin).json()] == [review.id]
    assert raw_client.get("/admin/company-reviews?status=hidden", headers=admin).json() == []


def test_admin_clear_prevents_a_second_auto_hide(raw_client, make_user, auth_headers, company_id, db_session):
    users = _fill(raw_client, make_user, auth_headers, company_id, 5)
    review = db_session.query(CompanyReview).filter(CompanyReview.user_id == users[0].id).one()
    first = [make_user("job_seeker") for _ in range(3)]
    _age(db_session, first)
    for reporter in first:
        _report(raw_client, auth_headers, review, reporter)
    db_session.refresh(review)
    assert review.status == "pending"
    admin = auth_headers(make_user("admin"))
    assert raw_client.post(f"/admin/company-reviews/{review.id}/unhide", headers=admin).json()["status"] == "visible"
    db_session.refresh(review)
    assert review.moderation_cleared_at is not None
    more = [make_user("job_seeker") for _ in range(4)]
    _age(db_session, more)
    for reporter in more:
        assert _report(raw_client, auth_headers, review, reporter).status_code == 201
    db_session.refresh(review)
    assert review.status == "visible" and review.report_count == 4


def test_recruiter_cannot_write_reviews(raw_client, make_user, auth_headers, company_id):
    assert _post(raw_client, company_id, make_user("recruiter"), auth_headers).status_code == 403
    assert raw_client.post(f"/companies/{company_id}/reviews", json=REVIEW).status_code == 401
    assert _post(raw_client, company_id, make_user("admin"), auth_headers).status_code == 201


def test_non_first_party_rows_need_no_user_but_first_party_does(db_session, company_id):
    from sqlalchemy.exc import IntegrityError

    fields = {"company_id": company_id, "relationship": "employed", "period_year": 2025, "rating_culture": 3, "rating_work_life": 3, "rating_pay_benefits": 3, "rating_management": 3, "rating_growth": 3}
    db_session.add(CompanyReview(source="first_party", **fields))
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()
    db_session.add(CompanyReview(source="licensed_import", external_ref="x-1", **fields))
    db_session.commit()
def test_warn_if_app_env_unset(monkeypatch, caplog):
    from app.main import warn_if_app_env_unset
    monkeypatch.setattr(settings, "__pydantic_fields_set__", set())
    with caplog.at_level(logging.WARNING):
        warn_if_app_env_unset()
    assert "APP_ENV is not set" in caplog.text
