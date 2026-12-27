"""Browser extension: pairing codes and scoped extension tokens
Revision ID: 0012_extension_auth
Revises: 0011_notifications_push
Create Date: 2026-07-03
"""
from collections.abc import Sequence
import sqlalchemy as sa
from alembic import op
revision: str = "0012_extension_auth"
down_revision: str | None = "0011_notifications_push"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None
def upgrade() -> None:
    op.create_table(
        "extension_pairings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("code_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("code_hash", name="uq_extension_pairings_code_hash"),
    )
    op.create_index("ix_extension_pairings_id", "extension_pairings", ["id"])
    op.create_index("ix_extension_pairings_user_id", "extension_pairings", ["user_id"])
    op.create_table(
        "extension_tokens",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=60), nullable=False, server_default="Browser extension"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("token_hash", name="uq_extension_tokens_token_hash"),
    )
    op.create_index("ix_extension_tokens_id", "extension_tokens", ["id"])
    op.create_index("ix_extension_tokens_user_id", "extension_tokens", ["user_id"])
def downgrade() -> None:
    op.drop_table("extension_tokens")
    op.drop_table("extension_pairings")
