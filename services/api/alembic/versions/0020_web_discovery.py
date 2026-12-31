"""Web discovery: per-user opt-in and the query audit log
Revision ID: 0020_web_discovery
Revises: 0019_job_freshness
Create Date: 2027-01-06
"""
from collections.abc import Sequence
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql
revision: str = "0020_web_discovery"
down_revision: str | None = "0019_job_freshness"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None
def upgrade() -> None:
    tables = set(sa.inspect(op.get_bind()).get_table_names())
    if "web_discovery_settings" not in tables:
        op.create_table(
            "web_discovery_settings",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.String(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        )
        op.create_index("ix_web_discovery_settings_id", "web_discovery_settings", ["id"])
        op.create_index("ix_web_discovery_settings_user_id", "web_discovery_settings", ["user_id"], unique=True)
    if "web_discovery_log" not in tables:
        op.create_table(
            "web_discovery_log",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.String(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("provider", sa.String(30), nullable=False),
            sa.Column("queries", postgresql.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
            sa.Column("result_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        )
        op.create_index("ix_web_discovery_log_id", "web_discovery_log", ["id"])
        op.create_index("ix_web_discovery_log_user_id", "web_discovery_log", ["user_id"])
        op.create_index("ix_web_discovery_log_created_at", "web_discovery_log", ["created_at"])
def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS web_discovery_log")
    op.execute("DROP TABLE IF EXISTS web_discovery_settings")
