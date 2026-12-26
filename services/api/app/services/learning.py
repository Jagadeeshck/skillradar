from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.models import LearningResource

SEED_FILE = Path(__file__).resolve().parent.parent / "data" / "learning_resources.json"
_SEED_FIELDS = ("title", "provider", "type", "level", "is_free", "language", "est_hours")


def load_seed_entries() -> list[dict[str, Any]]:
    data = json.loads(SEED_FILE.read_text(encoding="utf-8"))
    return data if isinstance(data, list) else []


def seed_resources(db: Session) -> tuple[int, int]:
    """Idempotent upsert by (skill_name, url). Returns (created, updated). Never touches is_active or link status."""
    created = updated = 0
    for entry in load_seed_entries():
        row = (
            db.query(LearningResource)
            .filter(LearningResource.skill_name == entry["skill_name"], LearningResource.url == entry["url"])
            .first()
        )
        values = {key: entry.get(key) for key in _SEED_FIELDS if key in entry}
        if row is None:
            db.add(LearningResource(skill_name=entry["skill_name"], url=entry["url"], **values))
            created += 1
            continue
        if any(getattr(row, key) != value for key, value in values.items()):
            for key, value in values.items():
                setattr(row, key, value)
            updated += 1
    db.commit()
    return created, updated
