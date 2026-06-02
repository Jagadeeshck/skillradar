"""initial SkillRadar schema

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-06-02
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial_schema"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "companies",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("website", sa.String(length=500)),
        sa.Column("career_url", sa.String(length=500)),
        sa.Column("industry", sa.String(length=150)),
        sa.Column("hq_country", sa.String(length=100)),
        sa.Column("company_size", sa.String(length=100)),
        sa.Column("revenue_rank", sa.Integer()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("name"),
    )
    op.create_table(
        "skills",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("category", sa.String(length=100)),
        sa.UniqueConstraint("name"),
    )
    op.create_table(
        "jobs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("company_id", sa.Integer(), sa.ForeignKey("companies.id")),
        sa.Column("source", sa.String(length=100), nullable=False),
        sa.Column("external_job_id", sa.String(length=255)),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("city", sa.String(length=150)),
        sa.Column("country", sa.String(length=100)),
        sa.Column("remote_policy", sa.String(length=100)),
        sa.Column("seniority", sa.String(length=100)),
        sa.Column("employment_type", sa.String(length=100)),
        sa.Column("salary_min", sa.Numeric(12, 2)),
        sa.Column("salary_max", sa.Numeric(12, 2)),
        sa.Column("currency", sa.String(length=10)),
        sa.Column("posted_date", sa.Date()),
        sa.Column("closed_date", sa.Date()),
        sa.Column("status", sa.String(length=50)),
        sa.Column("apply_url", sa.String(length=800)),
        sa.Column("first_seen_at", sa.DateTime(timezone=True)),
        sa.Column("last_seen_at", sa.DateTime(timezone=True)),
        sa.Column("content_hash", sa.String(length=128)),
        sa.Column("role_family", sa.String(length=150)),
        sa.Column("skillradar_score", sa.Integer()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_table(
        "resume_profiles",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("original_filename", sa.String(length=255)),
        sa.Column("extracted_text", sa.Text()),
        sa.Column("summary", sa.Text()),
        sa.Column("seniority", sa.String(length=100)),
        sa.Column("target_roles", postgresql.JSONB(), nullable=False),
        sa.Column("extracted_skills", postgresql.JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_table(
        "ingestion_runs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("source", sa.String(length=100), nullable=False),
        sa.Column("status", sa.String(length=50), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("jobs_found", sa.Integer()),
        sa.Column("jobs_created", sa.Integer()),
        sa.Column("jobs_updated", sa.Integer()),
        sa.Column("error_message", sa.Text()),
    )
    op.create_table("job_skills", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("job_id", sa.Integer(), sa.ForeignKey("jobs.id"), nullable=False), sa.Column("skill_id", sa.Integer(), sa.ForeignKey("skills.id"), nullable=False), sa.Column("confidence", sa.Float()), sa.Column("evidence_text", sa.Text()), sa.Column("is_required", sa.Boolean()), sa.Column("is_core", sa.Boolean()))
    op.create_table("job_recommendations", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("resume_profile_id", sa.Integer(), sa.ForeignKey("resume_profiles.id"), nullable=False), sa.Column("job_id", sa.Integer(), sa.ForeignKey("jobs.id"), nullable=False), sa.Column("match_score", sa.Float()), sa.Column("match_summary", sa.Text()), sa.Column("missing_skills", postgresql.JSONB(), nullable=False), sa.Column("recommended_actions", postgresql.JSONB(), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()))


def downgrade() -> None:
    op.drop_table("job_recommendations")
    op.drop_table("job_skills")
    op.drop_table("ingestion_runs")
    op.drop_table("resume_profiles")
    op.drop_table("jobs")
    op.drop_table("skills")
    op.drop_table("companies")
