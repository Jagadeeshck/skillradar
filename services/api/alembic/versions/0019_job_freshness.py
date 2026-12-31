"""Job freshness: closed state on jobs, per-board reconcile bookkeeping on runs and boards
Revision ID: 0019_job_freshness
Revises: 0018_career_role_preferences
Create Date: 2027-01-05
"""
from collections.abc import Sequence
import sqlalchemy as sa
from alembic import op
revision: str = "0019_job_freshness"
down_revision: str | None = "0018_career_role_preferences"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None
# Databases built by create_all may already have some of these, so each column and index is checked first.
def _columns() -> list[tuple[str, sa.Column]]:
    return [
        ("jobs", sa.Column("closed_at", sa.DateTime(timezone=True))),
        ("jobs", sa.Column("closed_reason", sa.String(20))),
        ("jobs", sa.Column("missed_runs", sa.Integer(), nullable=False, server_default="0")),
        ("jobs", sa.Column("board_key", sa.String(150))),
        ("ingestion_runs", sa.Column("board_key", sa.String(150))),
        ("ingestion_runs", sa.Column("jobs_closed", sa.Integer(), nullable=False, server_default="0")),
        ("ingestion_runs", sa.Column("jobs_reopened", sa.Integer(), nullable=False, server_default="0")),
        ("ingestion_runs", sa.Column("complete", sa.Boolean(), nullable=False, server_default=sa.text("true"))),
        ("ingestion_runs", sa.Column("skipped_reason", sa.String(60))),
        ("company_boards", sa.Column("last_complete_at", sa.DateTime(timezone=True))),
        ("company_boards", sa.Column("origin", sa.String(20), nullable=False, server_default="registry")),
        ("company_boards", sa.Column("review_status", sa.String(20), nullable=False, server_default="approved")),
    ]
INDEXES = [("ix_jobs_board_key", "jobs"), ("ix_ingestion_runs_board_key", "ingestion_runs")]
BATCH_COUNTS = ["boards_total", "boards_ok", "boards_failed", "boards_skipped", "boards_suspicious", "jobs_seen", "jobs_created", "jobs_updated", "jobs_closed", "jobs_reopened", "es_deleted"]
def _create_batches() -> None:
    if "ingestion_batches" in sa.inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        "ingestion_batches",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("trigger", sa.String(20), nullable=False, server_default="scheduled"),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("status", sa.String(20), nullable=False, server_default="running"),
        *[sa.Column(name, sa.Integer(), nullable=False, server_default="0") for name in BATCH_COUNTS],
    )
    op.create_index("ix_ingestion_batches_id", "ingestion_batches", ["id"])
    op.create_index("ix_ingestion_batches_started_at", "ingestion_batches", ["started_at"])
    op.create_index("ix_ingestion_batches_completed_at", "ingestion_batches", ["completed_at"])
    op.create_index("ix_ingestion_batches_status", "ingestion_batches", ["status"])
def upgrade() -> None:
    _create_batches()
    inspector = sa.inspect(op.get_bind())
    for table, column in _columns():
        if column.name not in {item["name"] for item in inspector.get_columns(table)}:
            op.add_column(table, column)
    inspector = sa.inspect(op.get_bind())
    for name, table in INDEXES:
        if name not in {item["name"] for item in inspector.get_indexes(table)}:
            op.create_index(name, table, ["board_key"])
def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS ingestion_batches")
    for name, _table in INDEXES:
        op.execute(f"DROP INDEX IF EXISTS {name}")
    for table, column in reversed(_columns()):
        op.execute(f"ALTER TABLE {table} DROP COLUMN IF EXISTS {column.name}")
