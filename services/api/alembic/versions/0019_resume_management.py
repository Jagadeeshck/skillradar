"""Resume management: label, primary flag, update time and file facts on resume profiles
Revision ID: 0019_resume_management
Revises: 0018_career_role_preferences
Create Date: 2026-12-31
"""
from collections.abc import Sequence
from alembic import op
revision: str = "0019_resume_management"
down_revision: str | None = "0018_career_role_preferences"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None
def upgrade() -> None:
    # Databases built by create_all (the owner's) may already have these columns, so every step is guarded.
    op.execute("ALTER TABLE resume_profiles ADD COLUMN IF NOT EXISTS label VARCHAR(255)")
    op.execute("ALTER TABLE resume_profiles ADD COLUMN IF NOT EXISTS is_primary BOOLEAN NOT NULL DEFAULT false")
    op.execute("ALTER TABLE resume_profiles ADD COLUMN IF NOT EXISTS updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now()")
    op.execute("ALTER TABLE resume_profiles ADD COLUMN IF NOT EXISTS file_checks JSONB")
    # The newest resume of each user becomes the primary one, which is what every feature used until now.
    op.execute(
        """
        UPDATE resume_profiles SET is_primary = true
        WHERE id IN (
            SELECT DISTINCT ON (owner_user_id) id FROM resume_profiles
            WHERE owner_user_id IS NOT NULL
              AND owner_user_id NOT IN (SELECT owner_user_id FROM resume_profiles WHERE is_primary AND owner_user_id IS NOT NULL)
            ORDER BY owner_user_id, created_at DESC, id DESC
        )
        """
    )
def downgrade() -> None:
    for column in ("file_checks", "updated_at", "is_primary", "label"):
        op.execute(f"ALTER TABLE resume_profiles DROP COLUMN IF EXISTS {column}")
