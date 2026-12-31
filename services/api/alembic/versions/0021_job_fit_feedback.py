"""Job fit feedback: a job seeker's good or not-a-fit verdict on a job
Revision ID: 0021_job_fit_feedback
Revises: 0020_web_discovery
Create Date: 2026-12-31
"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0021_job_fit_feedback"
down_revision: str | None = "0020_web_discovery"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Databases built by create_all (the owner's) may already have the table, so skip it then.
    if sa.inspect(op.get_bind()).has_table("job_fit_feedback"):
        return
    op.create_table(
        "job_fit_feedback",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.String(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("job_id", sa.Integer(), sa.ForeignKey("jobs.id"), nullable=False),
        sa.Column("verdict", sa.String(10), nullable=False),
        sa.Column("reason", sa.String(30), nullable=True),
        sa.Column("job_role_family", sa.String(60), nullable=True),
        sa.Column("job_seniority", sa.String(30), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("user_id", "job_id", name="uq_job_fit_feedback_user_job"),
        sa.CheckConstraint("verdict in ('good', 'bad')", name="ck_job_fit_feedback_verdict"),
        sa.CheckConstraint(
            "reason is null or reason in ('wrong_seniority', 'wrong_domain', 'wrong_skills', 'wrong_location', 'other')",
            name="ck_job_fit_feedback_reason",
        ),
    )
    op.create_index("ix_job_fit_feedback_id", "job_fit_feedback", ["id"])
    op.create_index("ix_job_fit_feedback_user_id", "job_fit_feedback", ["user_id"])


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS job_fit_feedback")
