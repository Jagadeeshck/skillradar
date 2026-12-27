"""resume tools: stored resume versions and rewrite suggestions
Revision ID: 0008_resume_tools
Revises: 0007_skill_development
Create Date: 2026-06-23
"""
from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0008_resume_tools"
down_revision: str | None = "0007_skill_development"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "resume_documents",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("resume_profile_id", sa.Integer(), sa.ForeignKey("resume_profiles.id"), nullable=False),
        sa.Column("kind", sa.String(length=10), nullable=False, server_default="base"),
        sa.Column("target_job_id", sa.Integer(), sa.ForeignKey("jobs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("target_role", sa.String(length=100), nullable=True),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("variant", sa.String(length=10), nullable=False, server_default="en-GB"),
        sa.Column("template", sa.String(length=30), nullable=False, server_default="ats-classic"),
        sa.Column("content", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_resume_documents_id", "resume_documents", ["id"])
    op.create_index("ix_resume_documents_user_id", "resume_documents", ["user_id"])
    op.create_index("ix_resume_documents_resume_profile_id", "resume_documents", ["resume_profile_id"])
    op.create_index(
        "uq_resume_documents_user_target_job", "resume_documents", ["user_id", "target_job_id"], unique=True,
        postgresql_where=sa.text("target_job_id IS NOT NULL"),
    )
    op.create_index(
        "uq_resume_documents_user_profile_base", "resume_documents", ["user_id", "resume_profile_id"], unique=True,
        postgresql_where=sa.text("kind = 'base'"),
    )
    op.create_table(
        "rewrite_suggestions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("document_id", sa.Integer(), sa.ForeignKey("resume_documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("path", sa.String(length=100), nullable=False),
        sa.Column("section", sa.String(length=30), nullable=False),
        sa.Column("before", sa.Text(), nullable=False, server_default=""),
        sa.Column("after", sa.Text(), nullable=False, server_default=""),
        sa.Column("reason", sa.Text(), nullable=False, server_default=""),
        sa.Column("status", sa.String(length=10), nullable=False, server_default="pending"),
        sa.Column("guardrail", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("mode", sa.String(length=10), nullable=False, server_default="rules"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_rewrite_suggestions_id", "rewrite_suggestions", ["id"])
    op.create_index("ix_rewrite_suggestions_user_id", "rewrite_suggestions", ["user_id"])
    op.create_index("ix_rewrite_suggestions_document_id", "rewrite_suggestions", ["document_id"])


def downgrade() -> None:
    op.drop_index("ix_rewrite_suggestions_document_id", table_name="rewrite_suggestions")
    op.drop_index("ix_rewrite_suggestions_user_id", table_name="rewrite_suggestions")
    op.drop_index("ix_rewrite_suggestions_id", table_name="rewrite_suggestions")
    op.drop_table("rewrite_suggestions")
    op.drop_index("uq_resume_documents_user_profile_base", table_name="resume_documents")
    op.drop_index("uq_resume_documents_user_target_job", table_name="resume_documents")
    op.drop_index("ix_resume_documents_resume_profile_id", table_name="resume_documents")
    op.drop_index("ix_resume_documents_user_id", table_name="resume_documents")
    op.drop_index("ix_resume_documents_id", table_name="resume_documents")
    op.drop_table("resume_documents")
