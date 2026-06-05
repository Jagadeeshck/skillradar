from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

logger = logging.getLogger("skillradar.business")

_ALLOWED_FRONTEND_EVENTS = {
    "page.view",
    "jobs.search",
    "job.viewed",
    "resume.upload.started",
    "resume.upload.completed",
    "resume.upload.failed",
    "recommendations.viewed",
    "source.created",
    "ingestion.run.started",
    "ingestion.run.completed",
    "ingestion.run.failed",
    "job.search.filtered",
    "job.apply.clicked",
    "recommendation.clicked",
    "resume.analysis.viewed",
}
_BUSINESS_KEYS = {
    "company",
    "role_family",
    "skillradar_score",
    "skills_count",
    "resume_file_type",
    "resume_seniority",
    "target_roles",
    "recommendations_count",
    "match_score_avg",
    "source",
    "jobs_found",
    "jobs_created",
    "jobs_updated",
    "jobs_failed",
    "jobs_parsed",
    "provider",
    "mode",
    "reason",
}
_REDACTED_KEYS = {"resume_text", "raw_resume_text", "extracted_text", "text", "content", "file_contents", "secret", "token", "password"}


def emit_job_created(*, company: str | None = None, role_family: str | None = None, skillradar_score: int | None = None, skills_count: int | None = None, source: str | None = None, **extra: Any) -> None:
    _emit("job.created", company=company, role_family=role_family, skillradar_score=skillradar_score, skills_count=skills_count, source=source, **extra)


def emit_job_classified(*, company: str | None = None, role_family: str | None = None, skillradar_score: int | None = None, skills_count: int | None = None, source: str | None = None, **extra: Any) -> None:
    _emit("job.classified", company=company, role_family=role_family, skillradar_score=skillradar_score, skills_count=skills_count, source=source, **extra)


def emit_resume_uploaded(*, resume_file_type: str | None = None, source: str | None = None, **extra: Any) -> None:
    _emit("resume.uploaded", resume_file_type=resume_file_type, source=source, **extra)


def emit_resume_analysed(*, skills_count: int | None = None, resume_file_type: str | None = None, resume_seniority: str | None = None, target_roles: list[str] | None = None, source: str | None = None, **extra: Any) -> None:
    _emit("resume.analysed", skills_count=skills_count, resume_file_type=resume_file_type, resume_seniority=resume_seniority, target_roles=target_roles, source=source, **extra)


def emit_recommendations_generated(*, recommendations_count: int | None = None, match_score_avg: float | None = None, target_roles: list[str] | None = None, source: str | None = None, **extra: Any) -> None:
    _emit("recommendations.generated", recommendations_count=recommendations_count, match_score_avg=match_score_avg, target_roles=target_roles, source=source, **extra)


def emit_elasticsearch_index_success(*, company: str | None = None, role_family: str | None = None, skillradar_score: int | None = None, skills_count: int | None = None, source: str | None = None, **extra: Any) -> None:
    _emit("elasticsearch.index.success", company=company, role_family=role_family, skillradar_score=skillradar_score, skills_count=skills_count, source=source, **extra)


def emit_elasticsearch_index_failure(*, company: str | None = None, role_family: str | None = None, source: str | None = None, **extra: Any) -> None:
    _emit("elasticsearch.index.failure", level=logging.WARNING, company=company, role_family=role_family, source=source, **extra)


def emit_ingestion_run_started(*, source: str | None = None, **extra: Any) -> None:
    _emit("ingestion.run.started", source=source, **extra)


def emit_ingestion_run_completed(*, source: str | None = None, jobs_found: int | None = None, jobs_created: int | None = None, jobs_updated: int | None = None, **extra: Any) -> None:
    _emit("ingestion.run.completed", source=source, jobs_found=jobs_found, jobs_created=jobs_created, jobs_updated=jobs_updated, **extra)


def emit_ingestion_run_failed(*, source: str | None = None, **extra: Any) -> None:
    _emit("ingestion.run.failed", level=logging.ERROR, source=source, **extra)



def emit_ingestion_provider_fetch_started(*, source: str | None = None, provider: str | None = None, mode: str | None = None, **extra: Any) -> None:
    _emit("ingestion.provider.fetch.started", event_category="ingestion", source=source, provider=provider, mode=mode, **extra)


def emit_ingestion_provider_fetch_completed(*, source: str | None = None, provider: str | None = None, mode: str | None = None, jobs_found: int | None = None, **extra: Any) -> None:
    _emit("ingestion.provider.fetch.completed", event_category="ingestion", source=source, provider=provider, mode=mode, jobs_found=jobs_found, **extra)


def emit_ingestion_parse_completed(*, source: str | None = None, provider: str | None = None, mode: str | None = None, jobs_found: int | None = None, jobs_parsed: int | None = None, **extra: Any) -> None:
    _emit("ingestion.parse.completed", event_category="ingestion", source=source, provider=provider, mode=mode, jobs_found=jobs_found, jobs_parsed=jobs_parsed, **extra)


def emit_ingestion_dedupe_completed(*, source: str | None = None, provider: str | None = None, mode: str | None = None, jobs_found: int | None = None, jobs_parsed: int | None = None, **extra: Any) -> None:
    _emit("ingestion.dedupe.completed", event_category="ingestion", source=source, provider=provider, mode=mode, jobs_found=jobs_found, jobs_parsed=jobs_parsed, **extra)


def emit_ingestion_persist_completed(*, source: str | None = None, provider: str | None = None, mode: str | None = None, jobs_created: int | None = None, jobs_updated: int | None = None, jobs_failed: int | None = None, **extra: Any) -> None:
    _emit("ingestion.persist.completed", event_category="ingestion", source=source, provider=provider, mode=mode, jobs_created=jobs_created, jobs_updated=jobs_updated, jobs_failed=jobs_failed, **extra)


def emit_ingestion_index_completed(*, source: str | None = None, provider: str | None = None, mode: str | None = None, jobs_found: int | None = None, jobs_failed: int | None = None, **extra: Any) -> None:
    _emit("ingestion.index.completed", event_category="ingestion", source=source, provider=provider, mode=mode, jobs_found=jobs_found, jobs_failed=jobs_failed, **extra)


def emit_ingestion_source_blocked_for_compliance(*, source: str | None = None, provider: str | None = None, mode: str | None = None, reason: str | None = None, **extra: Any) -> None:
    _emit("ingestion.source.blocked_for_compliance", level=logging.WARNING, event_category="ingestion", source=source, provider=provider, mode=mode, reason=reason, **extra)


def emit_ingestion_source_failed(*, source: str | None = None, provider: str | None = None, mode: str | None = None, reason: str | None = None, **extra: Any) -> None:
    _emit("ingestion.source.failed", level=logging.ERROR, event_category="ingestion", source=source, provider=provider, mode=mode, reason=reason, **extra)

def emit_frontend_event(*, event_name: str, timestamp: datetime | None = None, session_id: str | None = None, user_id: str | None = None, page: str | None = None, attributes: dict[str, Any] | None = None) -> None:
    safe_attributes = _safe_attributes(attributes or {})
    payload = {
        "frontend.event_name": event_name,
        "frontend.timestamp": timestamp.isoformat() if timestamp else None,
        "frontend.session_id": session_id,
        "frontend.user_id": user_id,
        "url.path": page,
    }
    payload.update(safe_attributes)
    _emit("frontend.event", source="web", **payload)


def validate_frontend_event_name(event_name: str) -> bool:
    return event_name in _ALLOWED_FRONTEND_EVENTS


def _emit(action: str, level: int = logging.INFO, **values: Any) -> None:
    event_category = values.pop("event_category", None)
    ecs: dict[str, Any] = {"event.dataset": "skillradar.business", "event.action": action}
    if event_category is not None:
        ecs["event.category"] = event_category
    for key in _BUSINESS_KEYS:
        value = values.pop(key, None)
        if value is not None:
            ecs[f"skillradar.{key}"] = _safe_value(value)
    for key, value in values.items():
        if value is not None and not _is_redacted_key(key):
            ecs[key] = _safe_value(value)
    logger.log(level, f"SkillRadar business event: {action}", extra={"ecs": ecs})


def _safe_attributes(attributes: dict[str, Any]) -> dict[str, Any]:
    safe: dict[str, Any] = {}
    for key, value in attributes.items():
        if _is_redacted_key(key):
            continue
        safe[f"frontend.attributes.{key}"] = _safe_value(value)
    return safe


def _safe_value(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: _safe_value(item) for key, item in value.items() if not _is_redacted_key(str(key))}
    if isinstance(value, (list, tuple, set)):
        return [_safe_value(item) for item in value]
    if isinstance(value, str):
        return value[:300]
    return value


def _is_redacted_key(key: str) -> bool:
    lowered = key.lower()
    return any(redacted in lowered for redacted in _REDACTED_KEYS)
