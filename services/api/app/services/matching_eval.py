"""Offline evaluation of resume-to-job ranking on synthetic fixtures (tests/fixtures/matching).
Pattern: search_eval.py. Resumes go through the real rule-based parser (no LLM), jobs become transient ORM objects (no database),
and any ranker (resume, jobs) -> [(job, fit fraction)] can be measured. Metrics are precision@10 (grade >= 1 and grade 2),
nDCG@10, the share of the top 10 graded 0, and a role-family confusion matrix of the top 10.
"""
from __future__ import annotations
import json
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from app.models import Company, Job, JobSkill, ResumeProfile, Skill
from app.services.resume_parser import BasicResumeParser
from app.services.search_eval import ndcg_at_k
FIXTURE_DIR = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "matching"
K = 10
Ranker = Callable[[ResumeProfile, list[Job]], list[tuple[Job, float]]]
METRICS = ("precision", "strict_precision", "ndcg", "bad_rate")
@dataclass
class Fixtures:
    resume_texts: dict[str, str]
    resume_meta: dict[str, dict[str, Any]]
    job_rows: list[dict[str, Any]]
    grades: dict[str, dict[str, int]]
def load_fixtures() -> Fixtures:
    texts = {path.stem: path.read_text(encoding="utf-8") for path in sorted((FIXTURE_DIR / "resumes").glob("*.txt"))}
    labels = json.loads((FIXTURE_DIR / "labels.json").read_text(encoding="utf-8"))
    jobs = json.loads((FIXTURE_DIR / "jobs.json").read_text(encoding="utf-8"))
    return Fixtures(texts, labels["resumes"], jobs, labels["grades"])
def build_resume(text: str) -> ResumeProfile:
    """A transient ResumeProfile from the rule-based parser, shaped like the row the upload route stores."""
    analysis = BasicResumeParser().analyse(text, "resume.txt")
    return ResumeProfile(
        original_filename=analysis.original_filename,
        extracted_text=analysis.extracted_text,
        summary=analysis.summary,
        seniority=analysis.seniority,
        target_roles=list(analysis.target_roles),
        extracted_skills=[skill.name for skill in analysis.extracted_skills],
        years_experience=analysis.years_experience,
        education=list(analysis.education),
        titles=list(analysis.titles),
        parser=analysis.parser,
    )
def build_jobs(rows: list[dict[str, Any]]) -> list[Job]:
    """Transient Job/JobSkill/Skill/Company objects; nothing is added to a session."""
    skills: dict[str, Skill] = {}
    companies: dict[str, Company] = {}
    jobs: list[Job] = []
    for row in rows:
        job = Job(
            id=row["id"], title=row["title"], description=row["description"], status="open", source="greenhouse", role_family=row["role_family"],
            seniority=row["seniority"], country_code=row["country_code"], city=row["city"], work_mode=row["work_mode"], remote_policy=row["remote_policy"],
        )
        job.company = companies.setdefault(row["company"], Company(name=row["company"]))
        job.skills = [
            JobSkill(skill=skills.setdefault(item["name"], Skill(name=item["name"])), is_core=item["is_core"], is_required=item["is_required"])
            for item in row["skills"]
        ]
        jobs.append(job)
    return jobs
def precision_at_k(grades: list[int], k: int = K, strict: bool = False) -> float:
    top = grades[:k]
    if not top:
        return 0.0
    threshold = 2 if strict else 1
    return sum(1 for grade in top if grade >= threshold) / len(top)
def bad_rate_at_k(grades: list[int], k: int = K) -> float:
    top = grades[:k]
    return sum(1 for grade in top if grade == 0) / len(top) if top else 0.0
def evaluate_ranker(ranker: Ranker, fixtures: Fixtures | None = None) -> dict[str, Any]:
    """Per-resume metrics, macro averages and confusion counts. Jobs the ranker does not return count as unranked (never in the top 10)."""
    data = fixtures or load_fixtures()
    jobs = build_jobs(data.job_rows)
    family_of = {row["id"]: row["meta"]["family"] for row in data.job_rows}
    rows: list[dict[str, Any]] = []
    for resume_id, text in data.resume_texts.items():
        ranked = ranker(build_resume(text), jobs)
        ids = [job.id for job, _ in ranked]
        grades = data.grades[resume_id]
        top_grades = [grades[str(job_id)] for job_id in ids[:K]]
        rows.append(
            {
                "resume": resume_id,
                "family": data.resume_meta[resume_id]["family"],
                "precision": precision_at_k(top_grades),
                "strict_precision": precision_at_k(top_grades, strict=True),
                "ndcg": ndcg_at_k(ids, grades),
                "bad_rate": bad_rate_at_k(top_grades),
                "top": [{"job_id": job.id, "title": job.title, "fit": fit, "grade": grades[str(job.id)]} for job, fit in ranked[:K]],
                "confusion": dict(Counter(family_of[job_id] for job_id in ids[:K])),
            }
        )
    macro = {key: sum(row[key] for row in rows) / len(rows) for key in METRICS}
    confusion: dict[str, Counter[str]] = {}
    for row in rows:
        confusion.setdefault(row["family"], Counter()).update(row["confusion"])
    return {"rows": rows, "macro": macro, "confusion": {family: dict(counts) for family, counts in confusion.items()}, "jobs": len(jobs), "resumes": len(rows)}
def format_table(result: dict[str, Any], name: str) -> str:
    lines = [
        f"Ranker: {name}; {result['resumes']} resumes, {result['jobs']} jobs; metrics at k={K}",
        f"{'resume':<38} {'P@10':>6} {'strict':>7} {'nDCG':>6} {'bad':>6}",
    ]
    for row in result["rows"]:
        lines.append(f"{row['resume']:<38} {row['precision']:>6.2f} {row['strict_precision']:>7.2f} {row['ndcg']:>6.3f} {row['bad_rate']:>6.2f}")
    m = result["macro"]
    lines.append(f"{'MACRO':<38} {m['precision']:>6.2f} {m['strict_precision']:>7.2f} {m['ndcg']:>6.3f} {m['bad_rate']:>6.2f}")
    lines.append("")
    lines.append("Top-10 job families per resume (confusion, expected family first):")
    for row in result["rows"]:
        counts = ", ".join(f"{family}={n}" for family, n in sorted(row["confusion"].items(), key=lambda item: (-item[1], item[0])))
        lines.append(f"  {row['resume']} [{row['family']}]: {counts}")
    return "\n".join(lines)
