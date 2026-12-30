"""Career role preferences: a job seeker's pinned or hidden role families
Revision ID: 0018_career_role_preferences
Revises: 0017_company_logos
Create Date: 2026-12-30
"""
from collections.abc import Sequence
import sqlalchemy as sa
from alembic import op
revision: str = "0018_career_role_preferences"
down_revision: str | None = "0017_company_logos"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None
def upgrade() -> None:
    # Databases built by create_all (the owner's) may already have the table, so skip it then.
    if sa.inspect(op.get_bind()).has_table("career_role_preferences"):
        return
    op.create_table(
        "career_role_preferences",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.String(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("role_id", sa.String(60), nullable=False),
        sa.Column("state", sa.String(10), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("user_id", "role_id", name="uq_career_role_preferences_user_role"),
        sa.CheckConstraint("state in ('pinned', 'hidden')", name="ck_career_role_preferences_state"),
    )
    op.create_index("ix_career_role_preferences_id", "career_role_preferences", ["id"])
    op.create_index("ix_career_role_preferences_user_id", "career_role_preferences", ["user_id"])
def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS career_role_preferences")
