from __future__ import annotations

import hashlib
import importlib
import importlib.util
import logging
from contextlib import contextmanager
from typing import Any, Iterator

from app.core.apm import capture_span

logger = logging.getLogger(__name__)

_REDACTED_TOKENS = {
    "resume_text",
    "raw_resume_text",
    "extracted_text",
    "job_description",
    "description",
    "content",
    "body",
    "secret",
    "token",
    "password",
    "api_key",
    "authorization",
    "cookie",
}
_MAX_LABEL_VALUE_LENGTH = 80


def _elasticapm():
    if importlib.util.find_spec("elasticapm") is None:
        return None
    try:
        return importlib.import_module("elasticapm")
    except Exception:
        return None


def set_transaction_name(name: str) -> None:
    apm = _elasticapm()
    if apm is None:
        return
    try:
        apm.set_transaction_name(str(name)[:200])
    except Exception:
        logger.debug("Elastic APM transaction naming failed", exc_info=True)


def set_custom_context(context: dict[str, Any]) -> None:
    apm = _elasticapm()
    if apm is None:
        return
    try:
        apm.set_custom_context(_safe_context(context))
    except Exception:
        logger.debug("Elastic APM custom context failed", exc_info=True)


def set_safe_labels(labels: dict[str, Any]) -> None:
    apm = _elasticapm()
    if apm is None:
        return
    safe = _safe_labels(labels)
    if not safe:
        return
    try:
        apm.label(**safe)
    except Exception:
        logger.debug("Elastic APM labels failed", exc_info=True)


@contextmanager
def capture_observed_span(name: str, span_type: str, labels: dict[str, Any] | None = None) -> Iterator[None]:
    with capture_span(name, span_type, labels=_safe_labels(labels or {})):
        yield


def record_exception(exc: Exception, context: dict[str, Any] | None = None) -> None:
    apm = _elasticapm()
    safe_context = _safe_context(context or {})
    if apm is not None:
        try:
            apm.capture_exception()
            if safe_context:
                apm.set_custom_context(safe_context)
            return
        except Exception:
            logger.debug("Elastic APM exception capture failed", exc_info=True)
    logger.debug("Observed exception: %s", exc.__class__.__name__, extra={"ecs": safe_context})


def stable_hash(value: Any) -> str:
    return hashlib.sha256(str(value).encode("utf-8")).hexdigest()[:16]


def _safe_labels(labels: dict[str, Any]) -> dict[str, Any]:
    safe: dict[str, Any] = {}
    for key, value in labels.items():
        label_key = _normalise_key(str(key))
        if _is_sensitive(label_key):
            continue
        safe[label_key] = _low_cardinality_value(value)
    return safe


def _safe_context(context: dict[str, Any]) -> dict[str, Any]:
    safe: dict[str, Any] = {}
    for key, value in context.items():
        if _is_sensitive(str(key)):
            continue
        if isinstance(value, dict):
            safe[str(key)[:100]] = _safe_context(value)
        elif isinstance(value, (list, tuple, set)):
            safe[str(key)[:100]] = [_low_cardinality_value(item) for item in list(value)[:50]]
        else:
            safe[str(key)[:100]] = _safe_context_value(value)
    return safe


def _safe_context_value(value: Any) -> Any:
    if isinstance(value, str):
        return value[:300]
    return value


def _low_cardinality_value(value: Any) -> str | int | float | bool | None:
    if value is None or isinstance(value, (int, float, bool)):
        return value
    text = str(value)
    if len(text) <= _MAX_LABEL_VALUE_LENGTH:
        return text
    return f"hash:{stable_hash(text)}"


def _normalise_key(key: str) -> str:
    return key.lower().replace(" ", "_").replace("-", "_")[:100]


def _is_sensitive(key: str) -> bool:
    lowered = key.lower()
    return any(token in lowered for token in _REDACTED_TOKENS)
