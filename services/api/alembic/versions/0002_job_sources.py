"""add job sources registry

Revision ID: 0002_job_sources
Revises: 0001_initial_schema
Create Date: 2026-06-05
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002_job_sources"
down_revision: str | None = "0001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "job_sources",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("provider", sa.String(length=100), nullable=False),
        sa.Column("mode", sa.String(length=100), nullable=False),
        sa.Column("base_url", sa.String(length=800)),
        sa.Column("country_scope", sa.String(length=100)),
        sa.Column("global_scope", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("compliance_status", sa.String(length=50), nullable=False, server_default="needs_review"),
        sa.Column("notes", sa.Text()),
        sa.Column("last_run_at", sa.DateTime(timezone=True)),
        sa.Column("last_success_at", sa.DateTime(timezone=True)),
        sa.Column("last_failure_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("name"),
    )
    op.create_index("ix_job_sources_name", "job_sources", ["name"])
    op.create_index("ix_job_sources_provider", "job_sources", ["provider"])
    op.create_index("ix_job_sources_mode", "job_sources", ["mode"])
    op.create_index("ix_job_sources_enabled", "job_sources", ["enabled"])
    op.create_index("ix_job_sources_compliance_status", "job_sources", ["compliance_status"])


def downgrade() -> None:
    op.drop_table("job_sources")
