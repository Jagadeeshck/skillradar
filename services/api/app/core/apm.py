from __future__ import annotations

import importlib
import importlib.util
import logging
from contextlib import contextmanager
from typing import TYPE_CHECKING, Any, Iterator

if TYPE_CHECKING:
    from fastapi import FastAPI

logger = logging.getLogger(__name__)


def _settings():
    from app.core.config import settings

    return settings


_elasticapm_spec = importlib.util.find_spec("elasticapm")
_elasticapm_starlette_spec = importlib.util.find_spec("elasticapm.contrib.starlette") if _elasticapm_spec else None
elasticapm = importlib.import_module("elasticapm") if _elasticapm_spec else None
_starlette = importlib.import_module("elasticapm.contrib.starlette") if _elasticapm_starlette_spec else None
ElasticAPM = getattr(_starlette, "ElasticAPM", None) if _starlette else None
make_apm_client = getattr(_starlette, "make_apm_client", None) if _starlette else None


def configure_elastic_apm(app: "FastAPI") -> None:
    """Attach Elastic APM middleware when explicitly enabled and configured."""
    settings = _settings()
    if not settings.elastic_apm_enabled:
        logger.info("Elastic APM disabled", extra={"ecs": {"event.action": "elastic_apm.disabled"}})
        return
    if elasticapm is None or ElasticAPM is None or make_apm_client is None:
        logger.warning("Elastic APM enabled but elastic-apm package is unavailable")
        return
    if not settings.elastic_apm_server_url:
        logger.warning("Elastic APM enabled but ELASTIC_APM_SERVER_URL is empty")
        return

    config: dict[str, Any] = {
        "SERVICE_NAME": settings.elastic_apm_service_name,
        "SERVER_URL": settings.elastic_apm_server_url,
        "ENVIRONMENT": settings.elastic_apm_environment,
        "SERVICE_VERSION": settings.elastic_apm_service_version,
        "TRANSACTION_SAMPLE_RATE": settings.elastic_apm_transaction_sample_rate,
        "CAPTURE_BODY": settings.elastic_apm_capture_body,
        "CAPTURE_HEADERS": settings.elastic_apm_capture_headers,
    }
    if settings.elastic_apm_secret_token:
        config["SECRET_TOKEN"] = settings.elastic_apm_secret_token
    if settings.elastic_apm_api_key:
        config["API_KEY"] = settings.elastic_apm_api_key

    try:
        app.add_middleware(ElasticAPM, client=make_apm_client(config))
        logger.info("Elastic APM middleware configured", extra={"ecs": {"event.action": "elastic_apm.enabled"}})
    except Exception:
        logger.exception("Elastic APM configuration failed; continuing without APM")


@contextmanager
def capture_span(name: str, span_type: str = "app", labels: dict[str, Any] | None = None) -> Iterator[None]:
    """Capture a custom Elastic APM span, or no-op when APM is unavailable/disabled."""
    if elasticapm is None:
        yield
        return

    settings = _settings()
    if not settings.elastic_apm_enabled:
        yield
        return

    try:
        span_context = elasticapm.capture_span(name, span_type, labels=labels or {})
    except Exception:
        # Observability setup must never block product workflows.
        yield
        return

    with span_context:
        yield


def current_apm_ids() -> dict[str, str]:
    """Best-effort extraction of current Elastic APM trace identifiers."""
    if elasticapm is None:
        return {}
    try:
        traces_module = importlib.import_module("elasticapm.traces")
        execution_context = getattr(traces_module, "execution_context", None)
        if execution_context is None:
            return {}
        transaction = execution_context.get_transaction()
        span = execution_context.get_span()
        ids: dict[str, str] = {}
        trace_parent = getattr(transaction, "trace_parent", None)
        if trace_parent is not None:
            trace_id = getattr(trace_parent, "trace_id", None)
            transaction_id = getattr(trace_parent, "span_id", None)
            if trace_id:
                ids["trace.id"] = trace_id
            if transaction_id:
                ids["transaction.id"] = transaction_id
        span_id = getattr(span, "id", None) if span is not None else None
        if span_id:
            ids["span.id"] = span_id
        return ids
    except Exception:
        return {}

def set_transaction_name(name: str) -> None:
    """Best-effort route-level Elastic APM transaction naming."""
    if elasticapm is None:
        return
    try:
        elasticapm.set_transaction_name(str(name)[:200])
    except Exception:
        logger.debug("Elastic APM transaction naming failed", exc_info=True)

