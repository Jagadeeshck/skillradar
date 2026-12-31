"""Per-user fit feedback: 'Good fit' / 'Not a fit' with a reason, and its effect on that user's own ranking.
A bad vote removes the job for that user. Repeated reasons (two or more votes) lower similar jobs; a good vote lifts similar jobs a little.
Every effect is explained in why_not / why_fits. Rows hold job attributes only, never resume content; the export is aggregated and k-anonymous.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import Session, joinedload, selectinload

from app.models import Job, JobFitFeedback, JobSkill
from app.services.career_taxonomy import Taxonomy, load_taxonomy
from app.services.context_common import level_label
from app.services.fit_scale import to_percent
from app.services.job_understanding import JobProfile, build_job_profile

VERDICTS = ("good", "bad")
REASONS = ("wrong_seniority", "wrong_domain", "wrong_skills", "wrong_location", "other")
MIN_VOTES = 2  # same-reason votes needed before similar jobs are lowered
PENALTY, PENALTY_FLOOR = 0.8, 0.6  # one factor per kind of vote; the product never goes under the floor
LOCATION_PENALTY = 0.05  # equals the weight of the soft preferences part of the score
GOOD_BONUS = 0.05
MIN_SHOW_PERCENT = 50
K_ANONYMITY = 3
REASON_TEXT = {
    "wrong_seniority": "wrong seniority",
    "wrong_domain": "wrong domain",
    "wrong_skills": "wrong skills",
    "wrong_location": "wrong location",
}


def job_snapshot(job: Job, taxonomy: Taxonomy | None = None) -> tuple[str | None, str | None]:
    """(role family, seniority) of a job, stored with the vote for the offline export. Job attributes only."""
    profile = build_job_profile(job, taxonomy or load_taxonomy())
    family = profile.families[0] if profile.families else job.role_family
    seniority = level_label(profile.level, profile.track) or job.seniority
    return (family[:60] if family else None), (seniority.lower()[:30] if seniority else None)


def get_feedback(db: Session, user_id: str, job_id: int) -> JobFitFeedback | None:
    return db.query(JobFitFeedback).filter(JobFitFeedback.user_id == user_id, JobFitFeedback.job_id == job_id).first()


def list_feedback(db: Session, user_id: str) -> list[JobFitFeedback]:
    return db.query(JobFitFeedback).filter(JobFitFeedback.user_id == user_id).order_by(JobFitFeedback.id).all()


def upsert_feedback(db: Session, user_id: str, job: Job, verdict: str, reason: str | None) -> JobFitFeedback:
    family, seniority = job_snapshot(job)
    row = get_feedback(db, user_id, job.id)
    if row is None:
        row = JobFitFeedback(user_id=user_id, job_id=job.id, verdict=verdict)
        db.add(row)
    row.verdict, row.reason = verdict, (reason if verdict == "bad" else None)
    row.job_role_family, row.job_seniority = family, seniority
    db.commit()
    db.refresh(row)
    return row


def delete_feedback(db: Session, user_id: str, job_id: int) -> bool:
    row = get_feedback(db, user_id, job_id)
    if row is None:
        return False
    db.delete(row)
    db.commit()
    return True


@dataclass
class Vote:
    job_id: int
    verdict: str
    reason: str | None
    job: JobProfile
    missing: tuple[str, ...] = ()  # must-haves of the voted job the user's resume does not evidence (wrong_skills votes)


def _shares_family(a: JobProfile, b: JobProfile) -> bool:
    return bool(set(a.families) & set(b.families))


def _same_level(a: JobProfile, b: JobProfile) -> bool:
    return a.level is not None and a.level == b.level and a.track == b.track


class FeedbackSignal:
    """One user's votes, ready to adjust scores. Call bind() with the user's experience profile before apply()."""
    def __init__(self, votes: list[Vote]) -> None:
        self.votes = votes
        self.bad_ids = frozenset(v.job_id for v in votes if v.verdict == "bad")
        self._bound = False

    def bind(self, profile: Any, taxonomy: Taxonomy | None = None) -> FeedbackSignal:
        """Work out which must-haves each wrong_skills vote lacked evidence for."""
        from app.services.context_ranker import (
            score_job_for_resume,  # local import: context_ranker calls apply() on this object
        )
        taxonomy = taxonomy or load_taxonomy()
        for vote in self.votes:
            if vote.verdict == "bad" and vote.reason == "wrong_skills":
                vote.missing = tuple(score_job_for_resume(profile, vote.job, None, None, None, taxonomy).missing)
        self._bound = True
        return self

    def _factor(self, job: JobProfile) -> tuple[float, list[str]]:
        notes: list[str] = []
        factor = 1.0
        bad = [v for v in self.votes if v.verdict == "bad" and v.job_id != job.job_id]
        seniority = [v for v in bad if v.reason == "wrong_seniority" and _shares_family(v.job, job) and _same_level(v.job, job)]
        domain = [v for v in bad if v.reason == "wrong_domain" and _shares_family(v.job, job) and (not v.job.domains or set(v.job.domains) & set(job.domains))]
        skills = [v for v in bad if v.reason == "wrong_skills" and v.missing and job.must and len(set(job.must) & set(v.missing)) / len(job.must) >= 0.5]
        for reason, votes in (("wrong_seniority", seniority), ("wrong_domain", domain), ("wrong_skills", skills)):
            if len(votes) >= MIN_VOTES:
                factor *= PENALTY ** (len(votes) - MIN_VOTES + 1)
                notes.append(f"You marked {len(votes)} similar jobs as {REASON_TEXT[reason]}")
        return max(PENALTY_FLOOR, factor), notes

    def _location_hit(self, job: JobProfile) -> bool:
        for v in self.votes:
            if v.verdict == "bad" and v.reason == "wrong_location" and v.job_id != job.job_id and v.job.country_code and v.job.country_code == job.country_code and (not v.job.city or v.job.city == job.city):
                return True
        return False

    def _good_hit(self, job: JobProfile) -> bool:
        return any(v.verdict == "good" and v.job_id != job.job_id and _shares_family(v.job, job) and _same_level(v.job, job) for v in self.votes)

    def apply(self, score: Any, job: JobProfile) -> None:
        """Adjust a ContextScore in place: remove a job marked bad, lower or lift similar ones, explain why."""
        if job.job_id in self.bad_ids:
            score.fit, score.level, score.excluded = 0.0, "weak", True
            score.why_not.insert(0, "You marked this job as not a fit")
            return
        before = score.fit
        factor, notes = self._factor(job)
        fit = score.fit * factor
        if self._location_hit(job):
            fit -= LOCATION_PENALTY
            notes.append("You marked a similar job as wrong location")
        if fit < before:
            score.why_not[:0] = notes
        elif self._good_hit(job) and not score.caps and to_percent(before) >= MIN_SHOW_PERCENT:
            fit = min(before + GOOD_BONUS, score.ceiling)  # never above the ceiling or a cap, never across the show threshold
            if fit > before:
                score.why_fits.append("You marked a similar job as a good fit")
        score.fit = round(max(0.0, min(1.0, fit)), 4)
        percent = to_percent(score.fit)
        if percent < MIN_SHOW_PERCENT:
            score.level = "weak"
        elif score.level == "strong" and percent < 70:
            score.level = "good"


def load_signal(db: Session, user_id: str, taxonomy: Taxonomy | None = None) -> FeedbackSignal | None:
    """The user's own votes as a signal, or None when there are none (callers then score exactly as before)."""
    rows = list_feedback(db, user_id)
    if not rows:
        return None
    taxonomy = taxonomy or load_taxonomy()
    jobs = {
        job.id: job
        for job in db.query(Job).options(selectinload(Job.skills).joinedload(JobSkill.skill), joinedload(Job.company)).filter(Job.id.in_([r.job_id for r in rows])).all()
    }
    votes = [Vote(r.job_id, r.verdict, r.reason, build_job_profile(jobs[r.job_id], taxonomy)) for r in rows if r.job_id in jobs]
    return FeedbackSignal(votes) if votes else None


def bad_job_ids(db: Session, user_id: str) -> set[int]:
    return {r.job_id for r in db.query(JobFitFeedback.job_id).filter(JobFitFeedback.user_id == user_id, JobFitFeedback.verdict == "bad")}


def feedback_aggregate(db: Session) -> dict[str, Any]:
    """Counts by verdict x reason x role family x seniority. Cells with fewer than K_ANONYMITY distinct users are dropped.
    No user ids, emails or job text leave this function."""
    cells: dict[tuple[str, str, str, str], list[str]] = {}
    for row in db.query(JobFitFeedback).all():
        key = (row.verdict, row.reason or "none", row.job_role_family or "unknown", row.job_seniority or "unknown")
        cells.setdefault(key, []).append(row.user_id)
    items, suppressed = [], 0
    for (verdict, reason, family, seniority), users in sorted(cells.items()):
        if len(set(users)) < K_ANONYMITY:
            suppressed += 1
            continue
        items.append({"verdict": verdict, "reason": reason, "role_family": family, "seniority": seniority, "votes": len(users)})
    return {"k_anonymity": K_ANONYMITY, "suppressed_cells": suppressed, "items": items}
