"""Company logos fetched from each company's own website and cached in our database
Revision ID: 0017_company_logos
Revises: 0016_review_tombstone_marker
Create Date: 2026-12-29
"""
from collections.abc import Sequence
import sqlalchemy as sa
from alembic import op
revision: str = "0017_company_logos"
down_revision: str | None = "0016_review_tombstone_marker"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None
def upgrade() -> None:
    op.execute("ALTER TABLE companies ADD COLUMN IF NOT EXISTS logo_url VARCHAR(300)")
    op.execute("ALTER TABLE companies ADD COLUMN IF NOT EXISTS logo_status VARCHAR(20) NOT NULL DEFAULT 'none'")
    op.execute("ALTER TABLE companies ADD COLUMN IF NOT EXISTS logo_attempts INTEGER NOT NULL DEFAULT 0")
    op.execute("ALTER TABLE companies ADD COLUMN IF NOT EXISTS logo_attempted_at TIMESTAMP WITH TIME ZONE")
    # Databases built by create_all (the owner's) may already have the table, so skip it then.
    if sa.inspect(op.get_bind()).has_table("company_logos"):
        return
    op.create_table(
        "company_logos",
        sa.Column("company_id", sa.Integer(), sa.ForeignKey("companies.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("content_type", sa.String(50), nullable=False, server_default="image/png"),
        sa.Column("data", sa.LargeBinary(), nullable=False),
        sa.Column("source_url", sa.String(800)),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS company_logos")
    for column in ("logo_attempted_at", "logo_attempts", "logo_status", "logo_url"):
        op.execute(f"ALTER TABLE companies DROP COLUMN IF EXISTS {column}")
