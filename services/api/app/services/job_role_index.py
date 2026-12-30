"""In-memory index of open live jobs by career role family: counts, skills asked for and pay.
Families come from job title patterns, the job's legacy role family and its skills only (no description scan)."""
from __future__ import annotations
import re
import statistics
import time
from dataclasses import dataclass, field
from typing import Any
from sqlalchemy.orm import Session
from app.core.config import settings
from app.models import Job, JobSkill, Skill
from app.services.career_taxonomy import Family, Taxonomy
from app.services.insights import SALARY_SOURCES
from app.services.job_origin import LIVE_SOURCES
CACHE_SECONDS = 300
@dataclass(frozen=True)
class IndexedJob:
    id: int
    title: str
    company_id: int | None
    country_code: str | None
    city: str | None
    work_mode: str | None
    role_family: str | None
    employment_type: str | None
    currency: str | None
    salary_mid: float | None
    skills: frozenset[str]
    families: tuple[str, ...]
@dataclass
class JobRoleIndex:
    jobs: list[IndexedJob] = field(default_factory=list)
    def for_family(self, family_id: str) -> list[IndexedJob]:
        return [j for j in self.jobs if family_id in j.families]
    def open_count(self, family_id: str) -> int:
        return len(self.for_family(family_id))
    def jobs_asking(self, term: str, family_id: str) -> int:
        wanted = term.lower()
        return sum(1 for j in self.for_family(family_id) if wanted in j.skills)
    def salary(self, family_id: str, min_sample: int | None = None) -> dict[str, Any]:
        """Permanent jobs with a stated annual salary, grouped by currency; the largest currency group wins."""
        need = settings.min_salary_sample if min_sample is None else min_sample
        by_currency: dict[str, list[float]] = {}
        for job in self.for_family(family_id):
            if job.salary_mid is not None and job.currency and job.employment_type == "permanent":
                by_currency.setdefault(job.currency, []).append(job.salary_mid)
        if not by_currency:
            return {"status": "insufficient_data", "currency": None, "p25": None, "median": None, "p75": None, "sample_size": 0}
        currency, values = max(by_currency.items(), key=lambda kv: (len(kv[1]), kv[0]))
        if len(values) < need:
            return {"status": "insufficient_data", "currency": currency, "p25": None, "median": None, "p75": None, "sample_size": len(values)}
        q = statistics.quantiles(values, n=4, method="inclusive") if len(values) > 1 else [values[0]] * 3
        return {"status": "ok", "currency": currency, "p25": round(q[0]), "median": round(q[1]), "p75": round(q[2]), "sample_size": len(values)}
def families_for(title: str, legacy: str | None, taxonomy: Taxonomy, patterns: dict[str, re.Pattern[str]]) -> tuple[str, ...]:
    found = []
    for family in taxonomy.families:
        if patterns[family.id].search(title) or (legacy and legacy in family.job_legacy_families):
            found.append(family.id)
    return tuple(found)
def _patterns(taxonomy: Taxonomy) -> dict[str, re.Pattern[str]]:
    return {f.id: _title_pattern(f) for f in taxonomy.families}
def _title_pattern(family: Family) -> re.Pattern[str]:
    if not family.job_title_patterns:
        return re.compile(r"(?!x)x")
    return re.compile("|".join(rf"(?<![a-z0-9]){re.escape(p.strip())}(?![a-z0-9])" for p in family.job_title_patterns), re.IGNORECASE)
def build_index(db: Session, taxonomy: Taxonomy) -> JobRoleIndex:
    rows = (
        db.query(Job.id, Job.title, Job.company_id, Job.country_code, Job.city, Job.work_mode, Job.role_family, Job.employment_type,
                 Job.currency, Job.salary_source, Job.salary_min_annual, Job.salary_max_annual)
        .filter(Job.status == "open", Job.source.in_(sorted(LIVE_SOURCES)))
        .all()
    )
    skills: dict[int, set[str]] = {}
    for job_id, name in db.query(JobSkill.job_id, Skill.name).join(Skill, Skill.id == JobSkill.skill_id).join(Job, Job.id == JobSkill.job_id).filter(Job.status == "open", Job.source.in_(sorted(LIVE_SOURCES))):
        skills.setdefault(job_id, set()).add(name.lower())
    patterns = _patterns(taxonomy)
    jobs = []
    for r in rows:
        families = families_for(r.title or "", r.role_family, taxonomy, patterns)
        if not families:
            continue
        low, high = r.salary_min_annual, r.salary_max_annual
        has_pay = r.salary_source in SALARY_SOURCES and r.currency and (low is not None or high is not None)
        mid = (float(low if low is not None else high) + float(high if high is not None else low)) / 2 if has_pay else None
        jobs.append(IndexedJob(r.id, r.title, r.company_id, r.country_code, r.city, r.work_mode, r.role_family, r.employment_type, r.currency if has_pay else None, mid, frozenset(skills.get(r.id, ())), families))
    return JobRoleIndex(jobs)
_cache: tuple[float, JobRoleIndex] | None = None
def clear() -> None:
    global _cache
    _cache = None
def get_index(db: Session, taxonomy: Taxonomy, now: float | None = None) -> JobRoleIndex:
    global _cache
    stamp = time.monotonic() if now is None else now
    if _cache and stamp - _cache[0] < CACHE_SECONDS:
        return _cache[1]
    index = build_index(db, taxonomy)
    _cache = (stamp, index)
    return index
