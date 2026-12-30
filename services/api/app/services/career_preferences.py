"""Pin and hide choices for career role families."""
from __future__ import annotations
from sqlalchemy.orm import Session
from app.models import CareerRolePreference
def list_preferences(db: Session, user_id: str) -> dict[str, str]:
    rows = db.query(CareerRolePreference).filter(CareerRolePreference.user_id == user_id).all()
    return {row.role_id: row.state for row in rows}
def set_preference(db: Session, user_id: str, role_id: str, state: str) -> None:
    """state is pinned, hidden or none (none removes the row)."""
    row = db.query(CareerRolePreference).filter(CareerRolePreference.user_id == user_id, CareerRolePreference.role_id == role_id).first()
    if state == "none":
        if row is not None:
            db.delete(row)
    elif row is None:
        db.add(CareerRolePreference(user_id=user_id, role_id=role_id, state=state))
    else:
        row.state = state
    db.commit()
