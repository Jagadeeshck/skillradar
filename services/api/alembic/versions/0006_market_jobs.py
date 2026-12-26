"""market job columns: region, work mode, annual salary, dedup
Revision ID: 0006_market_jobs
Revises: 0005_saved_searches
Create Date: 2026-06-15
"""
from collections.abc import Sequence
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from alembic import op
revision: str = "0006_market_jobs"
down_revision: str | None = "0005_saved_searches"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None
def upgrade() -> None:
    op.add_column("jobs", sa.Column("country_code", sa.String(length=2), nullable=True))
    op.add_column("jobs", sa.Column("region", sa.String(length=20), nullable=True))
    op.add_column("jobs", sa.Column("work_mode", sa.String(length=20), nullable=True))
    op.add_column("jobs", sa.Column("salary_min_annual", sa.Numeric(12, 2), nullable=True))
    op.add_column("jobs", sa.Column("salary_max_annual", sa.Numeric(12, 2), nullable=True))
    op.add_column("jobs", sa.Column("salary_period", sa.String(length=10), nullable=True))
    op.add_column("jobs", sa.Column("salary_source", sa.String(length=10), nullable=True))
    op.add_column("jobs", sa.Column("dedup_key", sa.String(length=64), nullable=True))
    op.add_column("jobs", sa.Column("duplicate_sources", postgresql.JSONB(), nullable=True, server_default=sa.text("'[]'::jsonb")))
    op.create_index("ix_jobs_country_code", "jobs", ["country_code"])
    op.create_index("ix_jobs_region", "jobs", ["region"])
    op.create_index("ix_jobs_work_mode", "jobs", ["work_mode"])
    op.create_index("ix_jobs_dedup_key", "jobs", ["dedup_key"])
    op.create_index("ix_jobs_region_status", "jobs", ["region", "status"])
    op.create_table(
        "company_boards",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("provider", sa.String(length=50), nullable=False),
        sa.Column("board_id", sa.String(length=100), nullable=False),
        sa.Column("company_name", sa.String(length=255), nullable=False),
        sa.Column("region_hint", sa.String(length=20), nullable=True),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("last_status", sa.String(length=50), nullable=True),
        sa.Column("last_job_count", sa.Integer(), nullable=True),
        sa.Column("last_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("consecutive_failures", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("provider", "board_id", name="uq_company_boards_provider_board"),
    )
    op.create_index("ix_company_boards_provider", "company_boards", ["provider"])
    op.create_index("ix_company_boards_id", "company_boards", ["id"])
    op.execute("UPDATE jobs SET employment_type = 'contract' WHERE employment_type = 'temporary'")
    op.execute(
        "UPDATE jobs SET salary_source = 'structured' "
        "WHERE (salary_min IS NOT NULL OR salary_max IS NOT NULL) AND source NOT LIKE 'mock\\_%'"
    )
def downgrade() -> None:
    op.drop_table("company_boards")
    op.drop_index("ix_jobs_region_status", table_name="jobs")
    op.drop_index("ix_jobs_dedup_key", table_name="jobs")
    op.drop_index("ix_jobs_work_mode", table_name="jobs")
    op.drop_index("ix_jobs_region", table_name="jobs")
    op.drop_index("ix_jobs_country_code", table_name="jobs")
    for column in (
        "duplicate_sources",
        "dedup_key",
        "salary_source",
        "salary_period",
        "salary_max_annual",
        "salary_min_annual",
        "work_mode",
        "region",
        "country_code",
    ):
        op.drop_column("jobs", column)
