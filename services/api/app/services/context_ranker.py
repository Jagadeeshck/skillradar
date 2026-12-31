"""Context-aware fit between a resume's work history and a job: role family, seniority, must-have evidence, years, domain.

Rules, the career taxonomy and (optionally) local embeddings; no LLM and no embedding model are required. There is no
floor: an unrelated job scores low and callers drop it. Every explanation string is built from facts in the two profiles.
`score_job_for_resume` is the one scorer behind /jobs/fit, recommended companies, the career graph, the agent shortlist and
POST /recommendations/jobs.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Protocol

from app.models import AgentPreferences, Job, ResumeProfile
from app.services.career_taxonomy import Taxonomy, load_taxonomy
from app.services.context_common import TRACK_MGMT, domain_label, level_label
from app.services.experience_profile import ExperienceProfile, build_experience_profile
from app.services.fit_scale import to_percent
from app.services.job_understanding import JobProfile, build_job_profile

WEIGHTS = {"family": 0.30, "must_have": 0.30, "seniority": 0.20, "depth": 0.08, "domain": 0.07, "preferences": 0.05}
SECONDARY_ALIGNMENT, ADJACENT_ALIGNMENT, NO_FAMILY_EVIDENCE = 0.85, 0.55, 0.30
TANGENTIAL_CAP, SENIORITY_GAP_CAP, LOW_CONFIDENCE_CAP = 0.40, 0.50, 0.65
STRETCH_CAP = 0.65  # adjacent-only family, or less than half the must-haves evidenced: at best a stretch
TRACK_MISMATCH_CAP = 0.69  # manager against individual contributor: at most a stretch, never strong
WEAK_COVERAGE = 0.5
HIDDEN_FACTOR, PINNED_BONUS = 0.4, 0.05
NICE_WEIGHT = 0.2
ELIGIBLE_CEILING, UNQUALIFIED_CEILING, FULL_COVERAGE_FIT = 0.97, 0.89, 1.0
MIN_STRONG_COVERAGE = 0.8
STRONG_PERCENT, GOOD_PERCENT = 70, 50
RELATED_COSINE = 0.85
DEFAULT_YEARS = {1: 0.0, 2: 1.0, 3: 3.0, 4: 5.0, 5: 7.0, 6: 9.0, 7: 12.0}


class Embedder(Protocol):
    def embed(self, texts: list[str]) -> list[list[float]]: ...


@dataclass
class ContextScore:
    fit: float  # 0..1, no floor
    raw: float
    components: dict[str, float]
    level: str  # strong | good | stretch | weak
    why_fits: list[str] = field(default_factory=list)
    why_not: list[str] = field(default_factory=list)
    matched: list[str] = field(default_factory=list)  # job skills the resume has evidence for
    matched_must: list[str] = field(default_factory=list)  # the must-have ones among them
    missing: list[str] = field(default_factory=list)  # must-have skills with no evidence at all
    missing_nice: list[str] = field(default_factory=list)  # nice-to-have skills with no evidence
    caps: list[str] = field(default_factory=list)
    hidden: bool = False
    pinned: bool = False
    ceiling: float = 1.0  # highest fit this job may reach; a reranker blend never goes above it
    excluded: bool = False  # the user marked this job as not a fit; callers drop it

    @property
    def percent(self) -> int:
        return to_percent(self.fit)


def _cosine(a: list[float], b: list[float]) -> float:
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return sum(x * y for x, y in zip(a, b, strict=False)) / norm if norm else 0.0


class RelatedSkills:
    """Skills of the candidate that an embedder finds close to a required skill (optional; empty without an embedder)."""

    def __init__(self, embedder: Embedder | None, have: frozenset[str]) -> None:
        self._embedder, self._have, self._vectors, self._cache = embedder, sorted(have), {}, {}

    def _vector(self, name: str) -> list[float] | None:
        if name not in self._vectors:
            try:
                self._vectors[name] = self._embedder.embed([name])[0] if self._embedder is not None else None
            except Exception:  # noqa: BLE001  (an unavailable model must never break scoring)
                self._vectors[name] = None
        return self._vectors[name]

    def related(self, skill: str) -> str | None:
        if self._embedder is None or not self._have:
            return None
        if skill not in self._cache:
            target = self._vector(skill)
            best = None
            if target is not None:
                for name in self._have:
                    vector = self._vector(name)
                    if vector is not None and name != skill and _cosine(target, vector) >= RELATED_COSINE:
                        best = name
                        break
            self._cache[skill] = best
        return self._cache[skill]


def _adjacent(a: str, b: str, taxonomy: Taxonomy) -> bool:
    fa, fb = taxonomy.get(a), taxonomy.get(b)
    return bool((fa and b in fa.adjacent_from) or (fb and a in fb.adjacent_from))


def family_alignment(profile: ExperienceProfile, job: JobProfile, taxonomy: Taxonomy) -> float:
    if not profile.primary_family:
        return NO_FAMILY_EVIDENCE
    if not job.families:
        return 0.0
    if profile.primary_family in job.families:
        return 1.0
    if any(f in job.families for f in profile.secondary_families):
        return SECONDARY_ALIGNMENT
    if any(_adjacent(f, j, taxonomy) for f in profile.families() for j in job.families):
        return ADJACENT_ALIGNMENT
    return 0.0


def seniority_fit(profile: ExperienceProfile, job: JobProfile) -> tuple[float, int | None]:
    """(score, gap) where gap = job level - candidate level; None when either level is unknown."""
    if profile.level is None:
        return 0.6, None
    if job.level is None:
        return 0.7, None
    gap = job.level - profile.level
    if (job.track == TRACK_MGMT) != (profile.track == TRACK_MGMT):
        return 0.2, gap
    if gap == 0:
        return 1.0, 0
    if gap == -1:
        return 0.75, gap
    if gap == 1:
        return 0.7, gap
    return 0.25, gap


def skill_evidence(profile: ExperienceProfile, job: JobProfile, skill: str, related: RelatedSkills | None) -> float:
    entry = profile.skills.get(skill)
    if entry is not None:
        required = job.skill_years.get(skill)
        if entry.weighted_years >= 2.0 or (required is not None and entry.years >= required):
            return 1.0
        return 0.6 + 0.4 * min(1.0, entry.weighted_years / 2.0)
    if skill in profile.listed:
        return 0.6
    if related is not None and related.related(skill):
        return 0.5
    return 0.0


def _coverage(profile: ExperienceProfile, job: JobProfile, related: RelatedSkills | None) -> tuple[float, dict[str, float]]:
    evidence = {s: skill_evidence(profile, job, s, related) for s in (*job.must, *job.nice)}
    total = sum(1.0 for s in job.must) + sum(NICE_WEIGHT for _ in job.nice)
    if total == 0:
        return 0.5, evidence
    got = sum(evidence[s] for s in job.must) + sum(NICE_WEIGHT * evidence[s] for s in job.nice)
    return got / total, evidence


def _must_coverage(job: JobProfile, evidence: dict[str, float]) -> float:
    return sum(evidence[s] for s in job.must) / len(job.must) if job.must else 1.0


def experience_depth(profile: ExperienceProfile, job: JobProfile) -> tuple[float, float | None, float | None]:
    """(score, candidate years, required years). Neutral 0.5 when either side is unknown."""
    if profile.total_years is None:
        return 0.5, None, job.years_required
    own = max([profile.family_years.get(f, 0.0) for f in job.families] + [profile.skills[s].years for s in job.must if s in profile.skills] + [0.0])
    required = job.years_required if job.years_required is not None else DEFAULT_YEARS.get(job.level or 0)
    if required is None:
        return 0.5, own, None
    return (1.0 if required <= 0 else min(1.0, own / required)), own, required


def domain_fit(profile: ExperienceProfile, job: JobProfile) -> float:
    if not job.domains:
        return 0.5
    if not profile.domains:
        return 0.3
    return 1.0 if any(d in profile.domains for d in job.domains) else 0.2


def preference_fit(job: JobProfile, prefs: AgentPreferences | None) -> float:
    if prefs is None:
        return 1.0
    from app.services import agent_shortlist  # local import: agent_shortlist scores through this module

    return round(0.8 * agent_shortlist.work_fit(job, prefs) + 0.2 * agent_shortlist.salary_fit(job, None), 4)


def _years_phrase(years: float) -> str:
    return "under a year" if years < 1 else f"{years:.0f} yrs" if years >= 2 or abs(years - round(years)) < 0.25 else f"{years:.1f} yrs"


def _last_used(profile: ExperienceProfile, entry: Any) -> str:
    if entry.in_current_role:
        return "last used in your current role"
    if entry.last_used is not None:
        return f"last used in {entry.last_used // 12}"
    return "no end date on the role"


def score_job_for_resume(
    profile: ExperienceProfile,
    job: JobProfile,
    prefs: AgentPreferences | None = None,
    states: dict[str, str] | None = None,
    related: RelatedSkills | None = None,
    taxonomy: Taxonomy | None = None,
    feedback: Any = None,
) -> ContextScore:
    taxonomy = taxonomy or load_taxonomy()
    states = states or {}
    fam = family_alignment(profile, job, taxonomy)
    sen, gap = seniority_fit(profile, job)
    coverage, evidence = _coverage(profile, job, related)
    must_cov = _must_coverage(job, evidence)
    depth, own_years, required_years = experience_depth(profile, job)
    components = {
        "family": fam, "must_have": round(coverage, 4), "seniority": sen, "depth": round(depth, 4),
        "domain": domain_fit(profile, job), "preferences": preference_fit(job, prefs),
    }
    raw = sum(WEIGHTS[name] * components[name] for name in WEIGHTS)
    score, caps = raw, []
    if profile.primary_family and fam == 0.0:
        score = min(score, TANGENTIAL_CAP)
        caps.append("keyword overlap without a matching role family")
    if gap is not None and abs(gap) >= 2 and (job.track == TRACK_MGMT) == (profile.track == TRACK_MGMT):
        score = min(score, SENIORITY_GAP_CAP)
        caps.append("seniority gap of two levels or more")
    if profile.confidence == "low" or not profile.primary_family:
        score = min(score, LOW_CONFIDENCE_CAP)
        caps.append("not enough dated work history to judge fit")
    if fam == ADJACENT_ALIGNMENT:
        score = min(score, STRETCH_CAP)
        caps.append("role family is only adjacent to your experience")
    if job.must and must_cov < WEAK_COVERAGE:
        score = min(score, STRETCH_CAP)
        caps.append("fewer than half the must-haves are evidenced")
    if gap is not None and (job.track == TRACK_MGMT) != (profile.track == TRACK_MGMT):
        score = min(score, TRACK_MISMATCH_CAP)
        caps.append("management and individual contributor tracks differ")
    job_states = [states.get(f) for f in job.families]
    hidden = bool(job.families) and all(s == "hidden" for s in job_states)
    pinned = any(s == "pinned" for s in job_states)
    if hidden:
        score *= HIDDEN_FACTOR
        caps.append("role family hidden by you")
    elif pinned:
        score += PINNED_BONUS
    eligible = fam >= SECONDARY_ALIGNMENT and (gap is None or abs(gap) <= 1) and must_cov >= MIN_STRONG_COVERAGE and not caps and profile.confidence == "high"
    full = eligible and must_cov >= 0.999 and fam == 1.0 and sen == 1.0 and raw >= 0.95
    ceiling = ELIGIBLE_CEILING if eligible else UNQUALIFIED_CEILING
    fit = FULL_COVERAGE_FIT if full else round(max(0.0, min(score, ceiling)), 4)
    percent = to_percent(fit)
    level = "strong" if percent >= STRONG_PERCENT else "good" if percent >= GOOD_PERCENT else "weak"
    if level != "strong" and percent >= GOOD_PERCENT and (fam < 1.0 or (gap is not None and gap > 0)):
        level = "stretch"
    matched = [s for s in (*job.must, *job.nice) if evidence[s] > 0]
    missing = [s for s in job.must if evidence[s] == 0]
    result = ContextScore(fit, round(raw, 4), components, level, matched=matched, matched_must=[s for s in job.must if evidence[s] > 0], missing=missing, missing_nice=[s for s in job.nice if evidence[s] == 0], caps=caps, hidden=hidden, pinned=pinned, ceiling=1.0 if full else ceiling)
    _explain(result, profile, job, taxonomy, evidence, gap, own_years, required_years, fam)
    if feedback is not None:
        feedback.apply(result, job)  # this user's own good / not-a-fit votes (job_feedback.FeedbackSignal)
    return result


def _family_label(family_id: str | None, taxonomy: Taxonomy) -> str:
    family = taxonomy.get(family_id) if family_id else None
    return family.label.lower() if family else "other"


def _explain(result: ContextScore, profile: ExperienceProfile, job: JobProfile, taxonomy: Taxonomy, evidence: dict[str, float], gap: int | None,
             own_years: float | None, required_years: float | None, fam: float) -> None:
    backed = sorted((s for s in job.must if s in profile.skills and evidence[s] >= 0.6), key=lambda s: -profile.skills[s].years)
    for skill in backed[:2]:
        entry = profile.skills[skill]
        years = entry.years
        phrase = f"{_years_phrase(years)} {skill}" if years > 0 else f"{skill} in your work history"
        result.why_fits.append(f"{phrase}, {_last_used(profile, entry)}")
    listed_only = [s for s in job.must if s not in profile.skills and evidence[s] >= 0.6][:3]
    if listed_only:
        result.why_fits.append("You list " + ", ".join(listed_only) + " but your roles do not show it yet")
    if profile.level is not None and gap == 0:
        word = level_label(profile.level, profile.track) or "same"
        basis = "title history" if profile.level_basis == "title" else "years of experience"
        result.why_fits.append(f"{word.capitalize()} level matches your {basis}")
    if fam >= SECONDARY_ALIGNMENT and profile.primary_family:
        shared = next((f for f in job.families if f in profile.families()), None)
        result.why_fits.append(f"{_family_label(shared, taxonomy).capitalize()} is " + ("your main line of work" if shared == profile.primary_family else "part of your work history"))
    shared_domains = [d for d in job.domains if d in profile.domains]
    if shared_domains:
        result.why_fits.append(domain_label(shared_domains[0]) + " domain")
    if result.missing:
        result.why_not.append("Missing must-have: " + ", ".join(result.missing[:4]))
    if gap is not None and gap > 0 and result.components["seniority"] < 1.0:
        result.why_not.append(f"This is a {level_label(job.level, job.track)} role; your latest level is {level_label(profile.level, profile.track)}")
    elif gap is not None and gap < 0:
        result.why_not.append(f"This role sits below your {level_label(profile.level, profile.track)} level")
    if profile.level is not None and job.level is not None and (job.track == TRACK_MGMT) != (profile.track == TRACK_MGMT):
        result.why_not.append("This is a management role" if job.track == TRACK_MGMT else "This is an individual contributor role")
    if fam == 0.0 and profile.primary_family:
        mine = _family_label(profile.primary_family, taxonomy)
        result.why_not.append(f"This is a {_family_label(job.families[0], taxonomy)} role; your experience is mostly {mine}" if job.families else f"The role type is not one of the families your experience shows ({mine})")
    elif fam == ADJACENT_ALIGNMENT:
        result.why_not.append("The role family is next to your experience, not the same")
    if required_years and own_years is not None and own_years + 0.5 < required_years:
        shown = f"about {own_years:.1f} years" if own_years >= 0.5 else "none dated in your roles"
        result.why_not.append(f"Asks for {required_years:g}+ years; your matching experience is {shown}")
    if result.hidden:
        result.why_not.append("You hid this role family")
    if "not enough dated work history to judge fit" in result.caps:
        result.why_not.append("Your resume does not show enough dated work in one role family to judge level and years")


def resume_context(resume: ResumeProfile, today: date | None = None) -> ExperienceProfile:
    return build_experience_profile(resume, today)


class ResumeScorer:
    """One resume's experience profile built once, then used to score many jobs. This is what every ranking surface calls."""

    def __init__(
        self,
        resume: ResumeProfile,
        prefs: AgentPreferences | None = None,
        states: dict[str, str] | None = None,
        embedder: Embedder | None = None,
        today: date | None = None,
        feedback: Any = None,
    ) -> None:
        self.profile = build_experience_profile(resume, today)
        self.prefs, self.states, self.taxonomy = prefs, states or {}, load_taxonomy()
        self.feedback = feedback.bind(self.profile, self.taxonomy) if feedback is not None else None
        self.related = RelatedSkills(embedder, self.profile.listed | frozenset(self.profile.skills))

    def score(self, job: Job) -> ContextScore:
        return score_job_for_resume(self.profile, build_job_profile(job, self.taxonomy), self.prefs, self.states, self.related, self.taxonomy, self.feedback)


def rank_jobs(
    profile: ExperienceProfile,
    jobs: list[Job],
    embedder: Embedder | None = None,
    prefs: AgentPreferences | None = None,
    states: dict[str, str] | None = None,
) -> list[tuple[Job, ContextScore]]:
    related = RelatedSkills(embedder, profile.listed | frozenset(profile.skills))
    taxonomy = load_taxonomy()
    scored = [(job, score_job_for_resume(profile, build_job_profile(job, taxonomy), prefs, states, related, taxonomy)) for job in jobs]
    scored.sort(key=lambda pair: (-pair[1].fit, -pair[1].raw, pair[0].id))  # caps flatten ranks; the uncapped score breaks ties
    return scored


def context_rank(resume: ResumeProfile, jobs: list[Job], embedder: Embedder | None = None) -> list[tuple[Job, float]]:
    """Evaluation entry point with the legacy_rank signature: every job best first with its fit fraction."""
    return [(job, score.fit) for job, score in rank_jobs(resume_context(resume), jobs, embedder)]
