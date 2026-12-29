"""Company profiles: normalized names, origin, facts, first-party reviews
Revision ID: 0013_companies_reviews
Revises: 0012_extension_auth
Create Date: 2026-07-10
"""
from collections.abc import Sequence
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql
revision: str = "0013_companies_reviews"
down_revision: str | None = "0012_extension_auth"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None
RATINGS = ("rating_culture", "rating_work_life", "rating_pay_benefits", "rating_management", "rating_growth")
def upgrade() -> None:
    op.add_column("companies", sa.Column("normalized_name", sa.String(length=255), nullable=True))
    op.add_column("companies", sa.Column("origin", sa.String(length=20), nullable=False, server_default="demo"))
    op.add_column("companies", sa.Column("facts", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")))
    op.create_index("ix_companies_normalized_name", "companies", ["normalized_name"])
    op.create_table(
        "company_reviews",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("company_id", sa.Integer(), sa.ForeignKey("companies.id"), nullable=False),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("source", sa.String(length=30), nullable=False, server_default="first_party"),
        sa.Column("external_ref", sa.String(length=120), nullable=True),
        sa.Column("relationship", sa.String(length=20), nullable=False),
        sa.Column("period_year", sa.Integer(), nullable=False),
        *(sa.Column(name, sa.SmallInteger(), nullable=False) for name in RATINGS),
        sa.Column("interview_rating", sa.SmallInteger(), nullable=True),
        sa.Column("pros", sa.Text(), nullable=True),
        sa.Column("cons", sa.Text(), nullable=True),
        sa.Column("interview_notes", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="visible"),
        sa.Column("report_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("company_id", "user_id", "period_year", name="uq_company_reviews_company_user_year"),
        sa.CheckConstraint("source <> 'first_party' OR user_id IS NOT NULL", name="ck_company_reviews_first_party_user"),
        sa.CheckConstraint("relationship IN ('employed', 'former', 'interviewed')", name="ck_company_reviews_relationship"),
        sa.CheckConstraint("status IN ('visible', 'hidden', 'pending')", name="ck_company_reviews_status"),
        *(sa.CheckConstraint(f"{name} BETWEEN 1 AND 5", name=f"ck_company_reviews_{name}") for name in RATINGS),
        sa.CheckConstraint("interview_rating IS NULL OR interview_rating BETWEEN 1 AND 5", name="ck_company_reviews_interview_rating"),
    )
    op.create_index("ix_company_reviews_id", "company_reviews", ["id"])
    op.create_index("ix_company_reviews_company_id", "company_reviews", ["company_id"])
    op.create_table(
        "company_review_reports",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("review_id", sa.Integer(), sa.ForeignKey("company_reviews.id", ondelete="CASCADE"), nullable=False),
        sa.Column("reporter_user_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("reason", sa.String(length=50), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("review_id", "reporter_user_id", name="uq_company_review_reports_review_reporter"),
    )
    op.create_index("ix_company_review_reports_id", "company_review_reports", ["id"])
    op.create_index("ix_company_review_reports_review_id", "company_review_reports", ["review_id"])
    op.create_index("ix_company_review_reports_reporter_user_id", "company_review_reports", ["reporter_user_id"])
def downgrade() -> None:
    op.drop_table("company_review_reports")
    op.drop_table("company_reviews")
    op.drop_index("ix_companies_normalized_name", table_name="companies")
    op.drop_column("companies", "facts")
    op.drop_column("companies", "origin")
    op.drop_column("companies", "normalized_name")
