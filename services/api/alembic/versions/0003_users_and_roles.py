"""add users and resume ownership
Revision ID: 0003_users_and_roles
Revises: 0002_job_sources
Create Date: 2026-06-06
"""
from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from alembic import op

revision: str = "0003_users_and_roles"
down_revision: str | None = "0002_job_sources"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("email", sa.String(length=320)),
        sa.Column("role", sa.String(length=50), nullable=False),
        sa.Column("display_name", sa.String(length=255)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_users_role", "users", ["role"])
    op.add_column("resume_profiles", sa.Column("owner_user_id", sa.String(length=36), sa.ForeignKey("users.id")))
    op.create_index("ix_resume_profiles_owner_user_id", "resume_profiles", ["owner_user_id"])
    op.add_column("resume_profiles", sa.Column("years_experience", sa.Float()))
    op.add_column("resume_profiles", sa.Column("education", postgresql.JSONB()))
    op.add_column("resume_profiles", sa.Column("titles", postgresql.JSONB()))
    op.add_column("resume_profiles", sa.Column("parser", sa.String(length=50)))


def downgrade() -> None:
    op.drop_column("resume_profiles", "parser")
    op.drop_column("resume_profiles", "titles")
    op.drop_column("resume_profiles", "education")
    op.drop_column("resume_profiles", "years_experience")
    op.drop_index("ix_resume_profiles_owner_user_id", table_name="resume_profiles")
    op.drop_column("resume_profiles", "owner_user_id")
    op.drop_index("ix_users_role", table_name="users")
    op.drop_table("users")
