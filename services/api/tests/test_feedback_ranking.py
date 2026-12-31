from __future__ import annotations

from seeker_helpers import make_job, make_resume

from app.models import AgentPreferences, ResumeProfile
from app.services import job_feedback
from app.services.context_ranker import ResumeScorer
from app.services.semantic_profile import fit_jobs

SKILLS = ("Python", "PostgreSQL")


def _seeker(db, make_user):  # type: ignore[no-untyped-def]
    user = make_user("job_seeker")
    make_resume(db, user, skills=SKILLS)
    return user


def _backend(db, title="Senior Backend Engineer", skills=SKILLS, **fields):  # type: ignore[no-untyped-def]
    return make_job(db, title=title, skills=[(s, True, True) for s in skills], **fields)


def _fits(db, user):  # type: ignore[no-untyped-def]
    return {item.job.id: item for item in fit_jobs(db, user, 30).items}


def _vote(db, user, job, verdict="bad", reason=None):  # type: ignore[no-untyped-def]
    job_feedback.upsert_feedback(db, user.id, job, verdict, reason)


def test_no_votes_scores_exactly_as_before(db_session, make_user):
    user = _seeker(db_session, make_user)
    job = _backend(db_session)
    resume = db_session.query(ResumeProfile).one()
    assert job_feedback.load_signal(db_session, user.id) is None
    assert ResumeScorer(resume).score(job).fit == ResumeScorer(resume, feedback=None).score(job).fit


def test_bad_vote_removes_the_job_for_that_user_only(db_session, make_user):
    user, other = _seeker(db_session, make_user), _seeker(db_session, make_user)
    job = _backend(db_session)
    _vote(db_session, user, job, "bad", "other")
    assert job.id not in _fits(db_session, user)
    assert job.id in _fits(db_session, other)


def test_one_seniority_vote_is_not_enough_two_lower_similar_jobs(db_session, make_user):
    user = _seeker(db_session, make_user)
    voted = [_backend(db_session) for _ in range(2)]
    target = _backend(db_session)
    junior = _backend(db_session, title="Junior Backend Engineer")
    before = _fits(db_session, user)
    _vote(db_session, user, voted[0], "bad", "wrong_seniority")
    assert _fits(db_session, user)[target.id].fit == before[target.id].fit
    _vote(db_session, user, voted[1], "bad", "wrong_seniority")
    after = _fits(db_session, user)
    assert after[target.id].fit < before[target.id].fit
    assert after[target.id].fit >= round(before[target.id].fit * job_feedback.PENALTY_FLOOR, 4)
    assert "You marked 2 similar jobs as wrong seniority" in after[target.id].why_not
    assert after.get(junior.id) is None or after[junior.id].fit == before[junior.id].fit  # a different level is not touched


def test_penalty_never_goes_under_the_cumulative_cap(db_session, make_user):
    user = _seeker(db_session, make_user)
    voted = [_backend(db_session) for _ in range(6)]
    target = _backend(db_session)
    resume = db_session.query(ResumeProfile).one()
    base = ResumeScorer(resume).score(target).fit
    for job in voted:
        _vote(db_session, user, job, "bad", "wrong_seniority")
    signal = job_feedback.load_signal(db_session, user.id)
    score = ResumeScorer(resume, feedback=signal).score(target)
    assert score.fit == round(base * job_feedback.PENALTY_FLOOR, 4)


def test_wrong_domain_lowers_jobs_of_the_same_family(db_session, make_user):
    user = _seeker(db_session, make_user)
    voted = [_backend(db_session) for _ in range(2)]
    target = _backend(db_session)
    resume = db_session.query(ResumeProfile).one()
    base = ResumeScorer(resume).score(target)
    for job in voted:
        _vote(db_session, user, job, "bad", "wrong_domain")
    score = ResumeScorer(resume, feedback=job_feedback.load_signal(db_session, user.id)).score(target)
    assert score.fit < base.fit and "You marked 2 similar jobs as wrong domain" in score.why_not


def test_wrong_skills_lowers_jobs_dominated_by_the_missing_skills(db_session, make_user):
    user = _seeker(db_session, make_user)
    voted = [_backend(db_session, skills=("Python", "Kafka", "Scala")) for _ in range(2)]
    similar = _backend(db_session, skills=("Python", "Kafka", "Scala"))
    unrelated = _backend(db_session, skills=SKILLS)
    resume = db_session.query(ResumeProfile).one()
    plain = ResumeScorer(resume)
    for job in voted:
        _vote(db_session, user, job, "bad", "wrong_skills")
    scored = ResumeScorer(resume, feedback=job_feedback.load_signal(db_session, user.id))
    assert scored.score(similar).fit < plain.score(similar).fit
    assert "You marked 2 similar jobs as wrong skills" in scored.score(similar).why_not
    assert scored.score(unrelated).fit == plain.score(unrelated).fit


def test_wrong_location_only_lowers_by_the_soft_preference_weight(db_session, make_user):
    user = _seeker(db_session, make_user)
    voted = _backend(db_session, country_code="DE", city="Berlin")
    same_place = _backend(db_session, country_code="DE", city="Berlin")
    elsewhere = _backend(db_session, country_code="GB", city="London")
    resume = db_session.query(ResumeProfile).one()
    plain = ResumeScorer(resume)
    _vote(db_session, user, voted, "bad", "wrong_location")
    scored = ResumeScorer(resume, feedback=job_feedback.load_signal(db_session, user.id))
    assert scored.score(same_place).fit == round(max(0.0, plain.score(same_place).fit - job_feedback.LOCATION_PENALTY), 4)
    assert "You marked a similar job as wrong location" in scored.score(same_place).why_not
    assert scored.score(elsewhere).fit == plain.score(elsewhere).fit


def test_good_vote_lifts_similar_jobs_within_the_ceiling(db_session, make_user):
    user = _seeker(db_session, make_user)
    liked = _backend(db_session)
    target = _backend(db_session, skills=("Python", "Kafka"))
    resume = db_session.query(ResumeProfile).one()
    base = ResumeScorer(resume).score(target)
    _vote(db_session, user, liked, "good")
    score = ResumeScorer(resume, feedback=job_feedback.load_signal(db_session, user.id)).score(target)
    assert not base.caps and base.percent >= 50 and base.fit < base.ceiling
    assert score.fit == round(min(base.fit + job_feedback.GOOD_BONUS, base.ceiling), 4) > base.fit
    assert "You marked a similar job as a good fit" in score.why_fits


def test_bad_job_is_dropped_from_recommended_companies_career_graph_and_shortlist(db_session, make_user):
    from datetime import date

    from app.services.agent_shortlist import _score_candidates
    from app.services.company_profiles import recommended_companies
    user = _seeker(db_session, make_user)
    job = _backend(db_session, company="Initrode")
    assert recommended_companies(db_session, user)["items"]
    _vote(db_session, user, job, "bad", "other")
    assert recommended_companies(db_session, user)["items"] == []
    prefs = AgentPreferences(user_id=user.id)
    db_session.add(prefs)
    db_session.commit()
    resume = db_session.query(ResumeProfile).one()
    assert _score_candidates(db_session, [job], prefs, resume, date.today()) == []


def test_career_graph_hides_the_bad_job_row(db_session, make_user):
    from app.services.career_graph import _fits as graph_fits
    from app.services.career_graph import _job_rows
    from app.services.job_role_index import IndexedJob
    user = _seeker(db_session, make_user)
    keep, drop = _backend(db_session), _backend(db_session)
    _vote(db_session, user, drop, "bad", "other")
    resume = db_session.query(ResumeProfile).one()
    indexed = [IndexedJob(j.id, j.title, j.company_id, None, None, None, j.role_family, None, None, None, frozenset(), ()) for j in (keep, drop)]
    fits, _ = graph_fits(db_session, resume, None, {}, indexed)
    assert [r["id"] for r in _job_rows(indexed, fits)] == [str(keep.id)]


def test_closed_jobs_stay_out_of_the_fit_list_and_their_votes_still_count(db_session, make_user):
    user = _seeker(db_session, make_user)
    closed = [_backend(db_session, status="closed") for _ in range(2)]
    target = _backend(db_session)
    before = _fits(db_session, user)
    assert not any(job.id in before for job in closed)
    for job in closed:
        _vote(db_session, user, job, "bad", "wrong_seniority")
    after = _fits(db_session, user)
    assert after[target.id].fit < before[target.id].fit
