"""Deleted reviews keep only a minimal marker: ratings and relationship become nullable
Revision ID: 0016_review_tombstone_marker
Revises: 0015_review_tombstone
Create Date: 2026-07-14
"""
from collections.abc import Sequence
import sqlalchemy as sa
from alembic import op
revision: str = "0016_review_tombstone_marker"
down_revision: str | None = "0015_review_tombstone"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None
_COLUMNS = ("rating_culture", "rating_work_life", "rating_pay_benefits", "rating_management", "rating_growth")
def upgrade() -> None:
    for column in _COLUMNS:
        op.alter_column("company_reviews", column, existing_type=sa.SmallInteger(), nullable=True)
    op.alter_column("company_reviews", "relationship", existing_type=sa.String(20), nullable=True)
    # Existing tombstones (0015) still hold ratings: scrub them to the same marker.
    sets = ", ".join(f"{column} = NULL" for column in (*_COLUMNS, "interview_rating", "relationship", "pros", "cons", "interview_notes"))
    op.execute(f"UPDATE company_reviews SET {sets} WHERE status = 'deleted'")
def downgrade() -> None:
    # Markers have no ratings, so they cannot satisfy NOT NULL: remove them (same behaviour as the 0015 downgrade).
    op.execute("DELETE FROM company_review_reports WHERE review_id IN (SELECT id FROM company_reviews WHERE status = 'deleted')")
    op.execute("DELETE FROM company_reviews WHERE status = 'deleted'")
    op.alter_column("company_reviews", "relationship", existing_type=sa.String(20), nullable=False)
    for column in _COLUMNS:
        op.alter_column("company_reviews", column, existing_type=sa.SmallInteger(), nullable=False)
