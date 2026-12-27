"""SkillRadar Agent core: preferences, daily shortlist, apply packs and activity

Revision ID: 0010_agent_core
Revises: 0009_app_documents_interview
Create Date: 2026-07-01
"""
from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0010_agent_core"
down_revision: str | None = "0009_app_documents_interview"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _jsonb(name: str, default: str) -> sa.Column:
    return sa.Column(name, postgresql.JSONB(), nullable=False, server_default=sa.text(f"'{default}'::jsonb"))


def upgrade() -> None:
    op.create_table(
        "agent_preferences",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("paused", sa.Boolean(), nullable=False, server_default=sa.false()),
        _jsonb("titles", "[]"),
        _jsonb("role_families", "[]"),
        _jsonb("countries", "[]"),
        _jsonb("cities", "[]"),
        _jsonb("work_modes", "[]"),
        _jsonb("employment_types", "[]"),
        _jsonb("seniority", "[]"),
        _jsonb("include_companies", "[]"),
        _jsonb("avoid_companies", "[]"),
        sa.Column("salary_floor", sa.Integer(), nullable=True),
        sa.Column("currency", sa.String(length=3), nullable=False, server_default="GBP"),
        sa.Column("needs_sponsorship", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("shortlist_size", sa.Integer(), nullable=False, server_default="5"),
        sa.Column("timezone", sa.String(length=64), nullable=False, server_default="Europe/London"),
        sa.Column("use_ai", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("followup_days", sa.Integer(), nullable=False, server_default="7"),
        _jsonb("profile_answers", "{}"),
        sa.Column("last_shortlist_on", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("user_id", name="uq_agent_preferences_user_id"),
    )
    op.create_index("ix_agent_preferences_id", "agent_preferences", ["id"])
    op.create_index("ix_agent_preferences_user_id", "agent_preferences", ["user_id"])

    op.create_table(
        "agent_shortlist_items",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("job_id", sa.Integer(), sa.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("run_date", sa.Date(), nullable=False),
        sa.Column("rank", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("score", sa.Float(), nullable=False, server_default="0"),
        _jsonb("explanation", "{}"),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="pending"),
        sa.Column("dismiss_reason", sa.String(length=30), nullable=True),
        sa.Column("dismiss_note", sa.String(length=300), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("user_id", "job_id", name="uq_agent_shortlist_items_user_job"),
    )
    op.create_index("ix_agent_shortlist_items_id", "agent_shortlist_items", ["id"])
    op.create_index("ix_agent_shortlist_items_user_id", "agent_shortlist_items", ["user_id"])
    op.create_index("ix_agent_shortlist_items_job_id", "agent_shortlist_items", ["job_id"])
    op.create_index("ix_agent_shortlist_items_status", "agent_shortlist_items", ["status"])

    op.create_table(
        "agent_apply_packs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("item_id", sa.Integer(), sa.ForeignKey("agent_shortlist_items.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("resume_document_id", sa.Integer(), sa.ForeignKey("resume_documents.id", ondelete="SET NULL"), nullable=True),
        _jsonb("cover_letter", "{}"),
        _jsonb("recruiter_email", "{}"),
        _jsonb("screening_answers", "[]"),
        sa.Column("interview_link", sa.String(length=100), nullable=True),
        _jsonb("guardrail", "{}"),
        sa.Column("mode", sa.String(length=10), nullable=False, server_default="rules"),
        sa.Column("edited_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("item_id", name="uq_agent_apply_packs_item_id"),
    )
    op.create_index("ix_agent_apply_packs_id", "agent_apply_packs", ["id"])
    op.create_index("ix_agent_apply_packs_user_id", "agent_apply_packs", ["user_id"])

    op.create_table(
        "agent_activity",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("kind", sa.String(length=40), nullable=False),
        sa.Column("item_id", sa.Integer(), sa.ForeignKey("agent_shortlist_items.id", ondelete="SET NULL"), nullable=True),
        _jsonb("detail", "{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_agent_activity_id", "agent_activity", ["id"])
    op.create_index("ix_agent_activity_user_id", "agent_activity", ["user_id"])


def downgrade() -> None:
    op.drop_table("agent_activity")
    op.drop_table("agent_apply_packs")
    op.drop_table("agent_shortlist_items")
    op.drop_table("agent_preferences")
