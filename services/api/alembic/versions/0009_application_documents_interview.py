"""application documents (cover letters, recruiter emails) and interview preparation
Revision ID: 0009_app_documents_interview
Revises: 0008_resume_tools
Create Date: 2026-06-24
"""
from collections.abc import Sequence
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from alembic import op
revision: str = "0009_app_documents_interview"
down_revision: str | None = "0008_resume_tools"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None
def upgrade() -> None:
    op.create_table(
        "application_documents",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("application_id", sa.Integer(), sa.ForeignKey("job_applications.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("subject", sa.String(length=300), nullable=False, server_default=""),
        sa.Column("body", sa.Text(), nullable=False, server_default=""),
        sa.Column("mode", sa.String(length=10), nullable=False, server_default="rules"),
        sa.Column("guardrail", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("application_id", "kind", name="uq_application_documents_application_kind"),
    )
    op.create_index("ix_application_documents_id", "application_documents", ["id"])
    op.create_index("ix_application_documents_application_id", "application_documents", ["application_id"])
    op.create_index("ix_application_documents_user_id", "application_documents", ["user_id"])
    op.create_table(
        "interview_preps",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("job_id", sa.Integer(), sa.ForeignKey("jobs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("application_id", sa.Integer(), sa.ForeignKey("job_applications.id", ondelete="SET NULL"), nullable=True),
        sa.Column("target_role", sa.String(length=100), nullable=True),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("content", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_interview_preps_id", "interview_preps", ["id"])
    op.create_index("ix_interview_preps_user_id", "interview_preps", ["user_id"])
    op.create_index("ix_interview_preps_job_id", "interview_preps", ["job_id"])
    op.create_index("ix_interview_preps_application_id", "interview_preps", ["application_id"])
    op.create_table(
        "interview_attempts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("prep_id", sa.Integer(), sa.ForeignKey("interview_preps.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("question_key", sa.String(length=60), nullable=False),
        sa.Column("answer", sa.Text(), nullable=False, server_default=""),
        sa.Column("score", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("feedback", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("mode", sa.String(length=10), nullable=False, server_default="rules"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_interview_attempts_id", "interview_attempts", ["id"])
    op.create_index("ix_interview_attempts_prep_id", "interview_attempts", ["prep_id"])
    op.create_index("ix_interview_attempts_user_id", "interview_attempts", ["user_id"])
def downgrade() -> None:
    op.drop_index("ix_interview_attempts_user_id", table_name="interview_attempts")
    op.drop_index("ix_interview_attempts_prep_id", table_name="interview_attempts")
    op.drop_index("ix_interview_attempts_id", table_name="interview_attempts")
    op.drop_table("interview_attempts")
    op.drop_index("ix_interview_preps_application_id", table_name="interview_preps")
    op.drop_index("ix_interview_preps_job_id", table_name="interview_preps")
    op.drop_index("ix_interview_preps_user_id", table_name="interview_preps")
    op.drop_index("ix_interview_preps_id", table_name="interview_preps")
    op.drop_table("interview_preps")
    op.drop_index("ix_application_documents_user_id", table_name="application_documents")
    op.drop_index("ix_application_documents_application_id", table_name="application_documents")
    op.drop_index("ix_application_documents_id", table_name="application_documents")
    op.drop_table("application_documents")
