"""Company review soft delete (status 'deleted') and moderation_cleared_at
Revision ID: 0015_review_tombstone
Revises: 0014_schema_baseline_alignment
Create Date: 2026-07-13
"""
from collections.abc import Sequence
from alembic import op
revision: str = "0015_review_tombstone"
down_revision: str | None = "0014_schema_baseline_alignment"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None
def upgrade() -> None:
    # Idempotent: a create_all database stamped at 0013 may already have the new column and constraint.
    op.execute("ALTER TABLE company_reviews DROP CONSTRAINT IF EXISTS ck_company_reviews_status")
    op.create_check_constraint("ck_company_reviews_status", "company_reviews", "status IN ('visible', 'hidden', 'pending', 'deleted')")
    op.execute("ALTER TABLE company_reviews ADD COLUMN IF NOT EXISTS moderation_cleared_at TIMESTAMP WITH TIME ZONE")
def downgrade() -> None:
    # Tombstones hold no text; removing them restores the old rule that a deleted review leaves no row.
    op.execute("DELETE FROM company_review_reports WHERE review_id IN (SELECT id FROM company_reviews WHERE status = 'deleted')")
    op.execute("DELETE FROM company_reviews WHERE status = 'deleted'")
    op.drop_column("company_reviews", "moderation_cleared_at")
    op.drop_constraint("ck_company_reviews_status", "company_reviews", type_="check")
    op.create_check_constraint("ck_company_reviews_status", "company_reviews", "status IN ('visible', 'hidden', 'pending')")
