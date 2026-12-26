from __future__ import annotations

from datetime import date, timedelta

from app.models import Company, Job, JobSkill, Skill

TODAY = date(2025, 6, 30)


class FakeRedis:
    def __init__(self) -> None:
        self.store: dict[str, str] = {}
        self.ttls: dict[str, int] = {}
        self.gets = 0

    def get(self, key: str):  # type: ignore[no-untyped-def]
        self.gets += 1
        return self.store.get(key)

    def set(self, key: str, value: str, ex: int | None = None) -> bool:
        self.store[key] = value
        if ex:
            self.ttls[key] = ex
        return True

    def incr(self, key: str) -> int:
        self.store[key] = str(int(self.store.get(key, "0")) + 1)
        return int(self.store[key])

    def expire(self, key: str, seconds: int) -> bool:
        self.ttls[key] = seconds
        return True


def seed_job(db, title="Backend Engineer", company="Acme", source="greenhouse", days_ago=1, skills=(), **fields):  # type: ignore[no-untyped-def]
    row = db.query(Company).filter(Company.name == company).first() or Company(name=company)
    db.add(row)
    db.flush()
    values = {
        "company_id": row.id,
        "source": source,
        "title": title,
        "description": "d",
        "status": "open",
        "posted_date": TODAY - timedelta(days=days_ago),
        "role_family": "Backend Engineering",
        "region": "uk",
        "country_code": "GB",
        "work_mode": "onsite",
        "employment_type": "permanent",
    }
    values.update(fields)
    job = Job(**values)
    db.add(job)
    db.flush()
    for name in skills:
        skill = db.query(Skill).filter(Skill.name == name).first() or Skill(name=name, category="Backend")
        db.add(skill)
        db.flush()
        db.add(JobSkill(job_id=job.id, skill_id=skill.id, confidence=0.9))
    db.commit()
    return job


def salaried(low, high=None, currency="GBP", source="structured"):  # type: ignore[no-untyped-def]
    return {"salary_min_annual": low, "salary_max_annual": high if high is not None else low, "currency": currency, "salary_source": source}
