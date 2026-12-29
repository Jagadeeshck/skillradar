"""Align migration-built schemas with the models: missing indexes, NOT NULL columns and unique indexes
Revision ID: 0014_schema_baseline_alignment
Revises: 0013_companies_reviews
Create Date: 2026-07-12
"""
from collections.abc import Sequence
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql
revision: str = "0014_schema_baseline_alignment"
down_revision: str | None = "0013_companies_reviews"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None
# Rows holding NULL in a column this revision makes NOT NULL are filled first, with the model default, so the upgrade cannot fail on real data.
_BACKFILL: tuple[tuple[str, str, str], ...] = (
    *((table, column, "now()") for table, column in (
        ("application_events", "created_at"), ("companies", "created_at"), ("companies", "updated_at"),
        ("job_alerts", "created_at"), ("job_alerts", "updated_at"),
        ("job_applications", "status_updated_at"), ("job_applications", "created_at"), ("job_applications", "updated_at"),
        ("job_recommendations", "created_at"), ("job_sources", "created_at"), ("job_sources", "updated_at"),
        ("jobs", "created_at"), ("jobs", "updated_at"), ("notifications", "created_at"), ("resume_profiles", "created_at"),
        ("saved_searches", "created_at"), ("saved_searches", "updated_at"), ("users", "created_at"),
    )),
    ("ingestion_runs", "jobs_found", "0"), ("ingestion_runs", "jobs_created", "0"), ("ingestion_runs", "jobs_updated", "0"),
    ("job_alerts", "criteria", "'{}'"),
    ("job_recommendations", "match_score", "0"),
    ("job_skills", "confidence", "0"), ("job_skills", "is_required", "false"), ("job_skills", "is_core", "false"),
    ("jobs", "status", "'open'"), ("jobs", "skillradar_score", "0"), ("jobs", "duplicate_sources", "'[]'"),
)
# A database built by the old create_all startup and stamped at 0013 already has some of these objects, so every drop and create is idempotent.
def _drop_unique(table: str, name: str) -> None:
    op.execute(f'ALTER TABLE {table} DROP CONSTRAINT IF EXISTS "{name}"')
def _backfill_nulls() -> None:
    for table, column, value in _BACKFILL:
        op.execute(f"UPDATE {table} SET {column} = {value} WHERE {column} IS NULL")
def upgrade() -> None:
    _backfill_nulls()
    _drop_unique('agent_preferences', 'uq_agent_preferences_user_id')
    op.drop_index(op.f('ix_agent_preferences_user_id'), table_name='agent_preferences', if_exists=True)
    op.create_index(op.f('ix_agent_preferences_user_id'), 'agent_preferences', ['user_id'], unique=True, if_not_exists=True)
    op.alter_column('application_events', 'created_at',
               existing_type=postgresql.TIMESTAMP(timezone=True),
               nullable=False,
               existing_server_default=sa.text('now()'))
    op.alter_column('companies', 'created_at',
               existing_type=postgresql.TIMESTAMP(timezone=True),
               nullable=False,
               existing_server_default=sa.text('now()'))
    op.alter_column('companies', 'updated_at',
               existing_type=postgresql.TIMESTAMP(timezone=True),
               nullable=False,
               existing_server_default=sa.text('now()'))
    _drop_unique('companies', 'companies_name_key')
    op.create_index(op.f('ix_companies_id'), 'companies', ['id'], unique=False, if_not_exists=True)
    op.create_index(op.f('ix_companies_name'), 'companies', ['name'], unique=True, if_not_exists=True)
    op.alter_column('ingestion_runs', 'jobs_found',
               existing_type=sa.INTEGER(),
               nullable=False)
    op.alter_column('ingestion_runs', 'jobs_created',
               existing_type=sa.INTEGER(),
               nullable=False)
    op.alter_column('ingestion_runs', 'jobs_updated',
               existing_type=sa.INTEGER(),
               nullable=False)
    op.create_index(op.f('ix_ingestion_runs_id'), 'ingestion_runs', ['id'], unique=False, if_not_exists=True)
    op.create_index(op.f('ix_ingestion_runs_source'), 'ingestion_runs', ['source'], unique=False, if_not_exists=True)
    op.alter_column('job_alerts', 'criteria',
               existing_type=postgresql.JSONB(astext_type=sa.Text()),
               nullable=False)
    op.alter_column('job_alerts', 'created_at',
               existing_type=postgresql.TIMESTAMP(timezone=True),
               nullable=False,
               existing_server_default=sa.text('now()'))
    op.alter_column('job_alerts', 'updated_at',
               existing_type=postgresql.TIMESTAMP(timezone=True),
               nullable=False,
               existing_server_default=sa.text('now()'))
    op.alter_column('job_applications', 'status_updated_at',
               existing_type=postgresql.TIMESTAMP(timezone=True),
               nullable=False,
               existing_server_default=sa.text('now()'))
    op.alter_column('job_applications', 'created_at',
               existing_type=postgresql.TIMESTAMP(timezone=True),
               nullable=False,
               existing_server_default=sa.text('now()'))
    op.alter_column('job_applications', 'updated_at',
               existing_type=postgresql.TIMESTAMP(timezone=True),
               nullable=False,
               existing_server_default=sa.text('now()'))
    op.alter_column('job_recommendations', 'match_score',
               existing_type=sa.DOUBLE_PRECISION(precision=53),
               nullable=False)
    op.alter_column('job_recommendations', 'created_at',
               existing_type=postgresql.TIMESTAMP(timezone=True),
               nullable=False,
               existing_server_default=sa.text('now()'))
    op.create_index(op.f('ix_job_recommendations_id'), 'job_recommendations', ['id'], unique=False, if_not_exists=True)
    op.create_index(op.f('ix_job_recommendations_job_id'), 'job_recommendations', ['job_id'], unique=False, if_not_exists=True)
    op.create_index(op.f('ix_job_recommendations_resume_profile_id'), 'job_recommendations', ['resume_profile_id'], unique=False, if_not_exists=True)
    op.alter_column('job_skills', 'confidence',
               existing_type=sa.DOUBLE_PRECISION(precision=53),
               nullable=False)
    op.alter_column('job_skills', 'is_required',
               existing_type=sa.BOOLEAN(),
               nullable=False)
    op.alter_column('job_skills', 'is_core',
               existing_type=sa.BOOLEAN(),
               nullable=False)
    op.create_index(op.f('ix_job_skills_id'), 'job_skills', ['id'], unique=False, if_not_exists=True)
    op.create_index(op.f('ix_job_skills_job_id'), 'job_skills', ['job_id'], unique=False, if_not_exists=True)
    op.create_index(op.f('ix_job_skills_skill_id'), 'job_skills', ['skill_id'], unique=False, if_not_exists=True)
    op.alter_column('job_sources', 'created_at',
               existing_type=postgresql.TIMESTAMP(timezone=True),
               nullable=False,
               existing_server_default=sa.text('now()'))
    op.alter_column('job_sources', 'updated_at',
               existing_type=postgresql.TIMESTAMP(timezone=True),
               nullable=False,
               existing_server_default=sa.text('now()'))
    _drop_unique('job_sources', 'job_sources_name_key')
    op.drop_index(op.f('ix_job_sources_name'), table_name='job_sources', if_exists=True)
    op.create_index(op.f('ix_job_sources_name'), 'job_sources', ['name'], unique=True, if_not_exists=True)
    op.create_index(op.f('ix_job_sources_id'), 'job_sources', ['id'], unique=False, if_not_exists=True)
    op.alter_column('jobs', 'status',
               existing_type=sa.VARCHAR(length=50),
               nullable=False)
    op.alter_column('jobs', 'skillradar_score',
               existing_type=sa.INTEGER(),
               nullable=False)
    op.alter_column('jobs', 'duplicate_sources',
               existing_type=postgresql.JSONB(astext_type=sa.Text()),
               nullable=False,
               existing_server_default=sa.text("'[]'::jsonb"))
    op.alter_column('jobs', 'created_at',
               existing_type=postgresql.TIMESTAMP(timezone=True),
               nullable=False,
               existing_server_default=sa.text('now()'))
    op.alter_column('jobs', 'updated_at',
               existing_type=postgresql.TIMESTAMP(timezone=True),
               nullable=False,
               existing_server_default=sa.text('now()'))
    op.create_index(op.f('ix_jobs_city'), 'jobs', ['city'], unique=False, if_not_exists=True)
    op.create_index(op.f('ix_jobs_company_id'), 'jobs', ['company_id'], unique=False, if_not_exists=True)
    op.create_index(op.f('ix_jobs_content_hash'), 'jobs', ['content_hash'], unique=False, if_not_exists=True)
    op.create_index(op.f('ix_jobs_country'), 'jobs', ['country'], unique=False, if_not_exists=True)
    op.create_index(op.f('ix_jobs_external_job_id'), 'jobs', ['external_job_id'], unique=False, if_not_exists=True)
    op.create_index(op.f('ix_jobs_id'), 'jobs', ['id'], unique=False, if_not_exists=True)
    op.create_index(op.f('ix_jobs_remote_policy'), 'jobs', ['remote_policy'], unique=False, if_not_exists=True)
    op.create_index(op.f('ix_jobs_role_family'), 'jobs', ['role_family'], unique=False, if_not_exists=True)
    op.create_index(op.f('ix_jobs_status'), 'jobs', ['status'], unique=False, if_not_exists=True)
    op.create_index(op.f('ix_jobs_title'), 'jobs', ['title'], unique=False, if_not_exists=True)
    _drop_unique('notification_settings', 'uq_notification_settings_user_id')
    op.drop_index(op.f('ix_notification_settings_user_id'), table_name='notification_settings', if_exists=True)
    op.create_index(op.f('ix_notification_settings_user_id'), 'notification_settings', ['user_id'], unique=True, if_not_exists=True)
    op.alter_column('notifications', 'created_at',
               existing_type=postgresql.TIMESTAMP(timezone=True),
               nullable=False,
               existing_server_default=sa.text('now()'))
    op.alter_column('resume_profiles', 'created_at',
               existing_type=postgresql.TIMESTAMP(timezone=True),
               nullable=False,
               existing_server_default=sa.text('now()'))
    op.create_index(op.f('ix_resume_profiles_id'), 'resume_profiles', ['id'], unique=False, if_not_exists=True)
    op.alter_column('saved_searches', 'created_at',
               existing_type=postgresql.TIMESTAMP(timezone=True),
               nullable=False,
               existing_server_default=sa.text('now()'))
    op.alter_column('saved_searches', 'updated_at',
               existing_type=postgresql.TIMESTAMP(timezone=True),
               nullable=False,
               existing_server_default=sa.text('now()'))
    _drop_unique('skills', 'skills_name_key')
    op.create_index(op.f('ix_skills_id'), 'skills', ['id'], unique=False, if_not_exists=True)
    op.create_index(op.f('ix_skills_name'), 'skills', ['name'], unique=True, if_not_exists=True)
    op.alter_column('users', 'created_at',
               existing_type=postgresql.TIMESTAMP(timezone=True),
               nullable=False,
               existing_server_default=sa.text('now()'))


def downgrade() -> None:
    op.alter_column('users', 'created_at',
               existing_type=postgresql.TIMESTAMP(timezone=True),
               nullable=True,
               existing_server_default=sa.text('now()'))
    op.drop_index(op.f('ix_skills_name'), table_name='skills')
    op.drop_index(op.f('ix_skills_id'), table_name='skills')
    op.create_unique_constraint(op.f('skills_name_key'), 'skills', ['name'], postgresql_nulls_not_distinct=False)
    op.alter_column('saved_searches', 'updated_at',
               existing_type=postgresql.TIMESTAMP(timezone=True),
               nullable=True,
               existing_server_default=sa.text('now()'))
    op.alter_column('saved_searches', 'created_at',
               existing_type=postgresql.TIMESTAMP(timezone=True),
               nullable=True,
               existing_server_default=sa.text('now()'))
    op.drop_index(op.f('ix_resume_profiles_id'), table_name='resume_profiles')
    op.alter_column('resume_profiles', 'created_at',
               existing_type=postgresql.TIMESTAMP(timezone=True),
               nullable=True,
               existing_server_default=sa.text('now()'))
    op.alter_column('notifications', 'created_at',
               existing_type=postgresql.TIMESTAMP(timezone=True),
               nullable=True,
               existing_server_default=sa.text('now()'))
    op.drop_index(op.f('ix_notification_settings_user_id'), table_name='notification_settings')
    op.create_index(op.f('ix_notification_settings_user_id'), 'notification_settings', ['user_id'], unique=False)
    op.create_unique_constraint(op.f('uq_notification_settings_user_id'), 'notification_settings', ['user_id'], postgresql_nulls_not_distinct=False)
    op.drop_index(op.f('ix_jobs_title'), table_name='jobs')
    op.drop_index(op.f('ix_jobs_status'), table_name='jobs')
    op.drop_index(op.f('ix_jobs_role_family'), table_name='jobs')
    op.drop_index(op.f('ix_jobs_remote_policy'), table_name='jobs')
    op.drop_index(op.f('ix_jobs_id'), table_name='jobs')
    op.drop_index(op.f('ix_jobs_external_job_id'), table_name='jobs')
    op.drop_index(op.f('ix_jobs_country'), table_name='jobs')
    op.drop_index(op.f('ix_jobs_content_hash'), table_name='jobs')
    op.drop_index(op.f('ix_jobs_company_id'), table_name='jobs')
    op.drop_index(op.f('ix_jobs_city'), table_name='jobs')
    op.alter_column('jobs', 'updated_at',
               existing_type=postgresql.TIMESTAMP(timezone=True),
               nullable=True,
               existing_server_default=sa.text('now()'))
    op.alter_column('jobs', 'created_at',
               existing_type=postgresql.TIMESTAMP(timezone=True),
               nullable=True,
               existing_server_default=sa.text('now()'))
    op.alter_column('jobs', 'duplicate_sources',
               existing_type=postgresql.JSONB(astext_type=sa.Text()),
               nullable=True,
               existing_server_default=sa.text("'[]'::jsonb"))
    op.alter_column('jobs', 'skillradar_score',
               existing_type=sa.INTEGER(),
               nullable=True)
    op.alter_column('jobs', 'status',
               existing_type=sa.VARCHAR(length=50),
               nullable=True)
    op.drop_index(op.f('ix_job_sources_id'), table_name='job_sources')
    op.drop_index(op.f('ix_job_sources_name'), table_name='job_sources')
    op.create_index(op.f('ix_job_sources_name'), 'job_sources', ['name'], unique=False)
    op.create_unique_constraint(op.f('job_sources_name_key'), 'job_sources', ['name'], postgresql_nulls_not_distinct=False)
    op.alter_column('job_sources', 'updated_at',
               existing_type=postgresql.TIMESTAMP(timezone=True),
               nullable=True,
               existing_server_default=sa.text('now()'))
    op.alter_column('job_sources', 'created_at',
               existing_type=postgresql.TIMESTAMP(timezone=True),
               nullable=True,
               existing_server_default=sa.text('now()'))
    op.drop_index(op.f('ix_job_skills_skill_id'), table_name='job_skills')
    op.drop_index(op.f('ix_job_skills_job_id'), table_name='job_skills')
    op.drop_index(op.f('ix_job_skills_id'), table_name='job_skills')
    op.alter_column('job_skills', 'is_core',
               existing_type=sa.BOOLEAN(),
               nullable=True)
    op.alter_column('job_skills', 'is_required',
               existing_type=sa.BOOLEAN(),
               nullable=True)
    op.alter_column('job_skills', 'confidence',
               existing_type=sa.DOUBLE_PRECISION(precision=53),
               nullable=True)
    op.drop_index(op.f('ix_job_recommendations_resume_profile_id'), table_name='job_recommendations')
    op.drop_index(op.f('ix_job_recommendations_job_id'), table_name='job_recommendations')
    op.drop_index(op.f('ix_job_recommendations_id'), table_name='job_recommendations')
    op.alter_column('job_recommendations', 'created_at',
               existing_type=postgresql.TIMESTAMP(timezone=True),
               nullable=True,
               existing_server_default=sa.text('now()'))
    op.alter_column('job_recommendations', 'match_score',
               existing_type=sa.DOUBLE_PRECISION(precision=53),
               nullable=True)
    op.alter_column('job_applications', 'updated_at',
               existing_type=postgresql.TIMESTAMP(timezone=True),
               nullable=True,
               existing_server_default=sa.text('now()'))
    op.alter_column('job_applications', 'created_at',
               existing_type=postgresql.TIMESTAMP(timezone=True),
               nullable=True,
               existing_server_default=sa.text('now()'))
    op.alter_column('job_applications', 'status_updated_at',
               existing_type=postgresql.TIMESTAMP(timezone=True),
               nullable=True,
               existing_server_default=sa.text('now()'))
    op.alter_column('job_alerts', 'updated_at',
               existing_type=postgresql.TIMESTAMP(timezone=True),
               nullable=True,
               existing_server_default=sa.text('now()'))
    op.alter_column('job_alerts', 'created_at',
               existing_type=postgresql.TIMESTAMP(timezone=True),
               nullable=True,
               existing_server_default=sa.text('now()'))
    op.alter_column('job_alerts', 'criteria',
               existing_type=postgresql.JSONB(astext_type=sa.Text()),
               nullable=True)
    op.drop_index(op.f('ix_ingestion_runs_source'), table_name='ingestion_runs')
    op.drop_index(op.f('ix_ingestion_runs_id'), table_name='ingestion_runs')
    op.alter_column('ingestion_runs', 'jobs_updated',
               existing_type=sa.INTEGER(),
               nullable=True)
    op.alter_column('ingestion_runs', 'jobs_created',
               existing_type=sa.INTEGER(),
               nullable=True)
    op.alter_column('ingestion_runs', 'jobs_found',
               existing_type=sa.INTEGER(),
               nullable=True)
    op.drop_index(op.f('ix_companies_name'), table_name='companies')
    op.drop_index(op.f('ix_companies_id'), table_name='companies')
    op.create_unique_constraint(op.f('companies_name_key'), 'companies', ['name'], postgresql_nulls_not_distinct=False)
    op.alter_column('companies', 'updated_at',
               existing_type=postgresql.TIMESTAMP(timezone=True),
               nullable=True,
               existing_server_default=sa.text('now()'))
    op.alter_column('companies', 'created_at',
               existing_type=postgresql.TIMESTAMP(timezone=True),
               nullable=True,
               existing_server_default=sa.text('now()'))
    op.alter_column('application_events', 'created_at',
               existing_type=postgresql.TIMESTAMP(timezone=True),
               nullable=True,
               existing_server_default=sa.text('now()'))
    op.drop_index(op.f('ix_agent_preferences_user_id'), table_name='agent_preferences')
    op.create_index(op.f('ix_agent_preferences_user_id'), 'agent_preferences', ['user_id'], unique=False)
    op.create_unique_constraint(op.f('uq_agent_preferences_user_id'), 'agent_preferences', ['user_id'], postgresql_nulls_not_distinct=False)
