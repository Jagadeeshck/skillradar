"""Re-run skill extraction and role classification on stored jobs.
Usage: python -m app.scripts.reclassify_jobs [--dry-run] [--source S] [--batch-size N]
Prints the share of jobs holding each of the top 10 skills before and after. Job text is never logged.
"""
from __future__ import annotations

import argparse
from collections import Counter

from sqlalchemy import func, select

from app.db.session import SessionLocal
from app.models import Job, JobSkill, Skill
from app.services import insights_cache
from app.services.classifier import classify_job
from app.services.job_classification import apply_classification


def _skill_counts(db, source: str | None) -> tuple[Counter[str], int]:  # type: ignore[no-untyped-def]
    job_filter = [Job.source == source] if source else []
    total = db.scalar(select(func.count(Job.id)).where(*job_filter)) or 0
    rows = db.execute(
        select(Skill.name, func.count(func.distinct(JobSkill.job_id)))
        .join(JobSkill, JobSkill.skill_id == Skill.id)
        .join(Job, Job.id == JobSkill.job_id)
        .where(*job_filter)
        .group_by(Skill.name)
    ).all()
    return Counter({name: int(count) for name, count in rows}), int(total)


def _share(count: int, total: int) -> float:
    return round(count / total * 100, 1) if total else 0.0


def reclassify(db, source: str | None = None, batch_size: int = 200, dry_run: bool = False) -> dict[str, object]:  # type: ignore[no-untyped-def]
    before, total = _skill_counts(db, source)
    after: Counter[str] = Counter()
    scanned = changed = 0
    last_id = 0
    while True:
        query = select(Job).where(Job.id > last_id).order_by(Job.id).limit(batch_size)
        if source:
            query = query.where(Job.source == source)
        jobs = db.scalars(query).all()
        if not jobs:
            break
        existing: dict[int, set[str]] = {}
        for job_id, name in db.execute(
            select(JobSkill.job_id, Skill.name).join(Skill, Skill.id == JobSkill.skill_id).where(JobSkill.job_id.in_([j.id for j in jobs]))
        ):
            existing.setdefault(job_id, set()).add(name)
        for job in jobs:
            classification = classify_job(job.title, job.description or "")
            names = {skill.name for skill in classification.skills}
            after.update(names)
            scanned += 1
            if names != existing.get(job.id, set()):
                changed += 1
            if not dry_run:
                apply_classification(db, job, classification)
        if not dry_run:
            db.commit()
        last_id = jobs[-1].id
    if not dry_run:
        insights_cache.bump_version()
    top = [name for name, _ in before.most_common(10)]
    top += [name for name, _ in after.most_common(10) if name not in top]
    return {
        "scanned": scanned,
        "changed": changed,
        "total": total,
        "dry_run": dry_run,
        "top": [(name, _share(before[name], total), _share(after[name], scanned)) for name in top[:10]],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Reclassify stored jobs with the current skill taxonomy and rules.")
    parser.add_argument("--dry-run", action="store_true", help="classify and report without writing")
    parser.add_argument("--source", help="only jobs from this source")
    parser.add_argument("--batch-size", type=int, default=200)
    args = parser.parse_args(argv)
    db = SessionLocal()
    try:
        report = reclassify(db, args.source, max(1, args.batch_size), args.dry_run)
    finally:
        db.close()
    mode = "dry run, nothing written" if report["dry_run"] else "written"
    print(f"scanned={report['scanned']} changed={report['changed']} ({mode})")
    print(f"{'skill':20} {'before %':>9} {'after %':>9}")
    for name, before_share, after_share in report["top"]:  # type: ignore[misc]
        print(f"{name:20} {before_share:>9} {after_share:>9}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
