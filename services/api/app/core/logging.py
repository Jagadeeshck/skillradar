from __future__ import annotations

import ipaddress
import json
import logging as py_logging
import sys
import time
import traceback
import uuid
from contextvars import ContextVar
from datetime import datetime, timezone
from typing import Any

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response
from starlette.types import ASGIApp

from app.core.apm import current_apm_ids
from app.core.config import settings

request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)

_RESERVED = {
    "name", "msg", "args", "levelname", "levelno", "pathname", "filename", "module", "exc_info", "exc_text", "stack_info",
    "lineno", "funcName", "created", "msecs", "relativeCreated", "thread", "threadName", "processName", "process", "message", "asctime",
}
_SECRET_KEYS = ("authorization", "cookie", "token", "secret", "api_key", "password", "resume_text", "extracted_text", "raw_text")


class ECSJsonFormatter(py_logging.Formatter):
    def format(self, record: py_logging.LogRecord) -> str:
        document: dict[str, Any] = {
            "@timestamp": datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
            "log.level": record.levelname.lower(),
            "message": record.getMessage(),
            "service.name": settings.elastic_apm_service_name,
            "service.version": settings.elastic_apm_service_version,
            "service.environment": settings.elastic_apm_environment,
        }
        document.update(current_apm_ids())
        request_id = request_id_var.get()
        if request_id:
            document["labels.request_id"] = request_id

        ecs_extra = getattr(record, "ecs", None)
        if isinstance(ecs_extra, dict):
            document.update(_sanitize(ecs_extra))

        for key, value in record.__dict__.items():
            if key in _RESERVED or key == "ecs" or key.startswith("_"):
                continue
            if key not in document:
                document[key] = _sanitize({key: value})[key]

        if record.exc_info:
            document["error.stack_trace"] = "".join(traceback.format_exception(*record.exc_info))
            document["error.type"] = record.exc_info[0].__name__ if record.exc_info[0] else None
        return json.dumps(document, default=str, separators=(",", ":"))


def configure_logging() -> None:
    handler = py_logging.StreamHandler(sys.stdout)
    handler.setFormatter(ECSJsonFormatter())
    root = py_logging.getLogger()
    root.handlers = [handler]
    root.setLevel(py_logging.INFO)
    py_logging.getLogger("uvicorn.access").disabled = True
    # httpx logs full request URLs (including query strings) at INFO.
    for noisy in ("httpx", "httpcore"):
        py_logging.getLogger(noisy).setLevel(py_logging.WARNING)


def get_ecs_logger(name: str) -> py_logging.Logger:
    return py_logging.getLogger(name)


class ECSAccessLogMiddleware(BaseHTTPMiddleware):
    def __init__(self, app: ASGIApp) -> None:
        super().__init__(app)
        self.logger = get_ecs_logger("skillradar.api.access")

    async def dispatch(self, request: Request, call_next) -> Response:  # type: ignore[no-untyped-def]
        request_id = request.headers.get("x-request-id") or str(uuid.uuid4())
        token = request_id_var.set(request_id)
        started = time.perf_counter_ns()
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
            return response
        except Exception:
            duration = time.perf_counter_ns() - started
            self.logger.exception(
                "Unhandled API exception",
                extra={"ecs": _request_fields(request, status_code, duration, request_id, "api.request.exception")},
            )
            raise
        finally:
            duration = time.perf_counter_ns() - started
            # call_next may not have produced a response on exception, but still emit one access event.
            self.logger.info(
                "API request completed",
                extra={"ecs": _request_fields(request, status_code, duration, request_id, "api.request")},
            )
            if "response" in locals():
                response.headers["x-request-id"] = request_id
            request_id_var.reset(token)


def truncate_ip(host: str | None) -> str | None:
    """Drop the host part of a client IP: IPv4 keeps /24, IPv6 keeps /48. Invalid input returns None."""
    if not host:
        return None
    try:
        address = ipaddress.ip_address(host.split("%", 1)[0])
    except ValueError:
        return None
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped is not None:
        address = address.ipv4_mapped
    prefix = 24 if address.version == 4 else 48
    return str(ipaddress.ip_network(f"{address}/{prefix}", strict=False).network_address)


def _request_fields(request: Request, status_code: int, duration_ns: int, request_id: str, action: str) -> dict[str, Any]:
    fields: dict[str, Any] = {
        "event.dataset": "skillradar.api",
        "event.action": action,
        "labels.request_id": request_id,
        "http.request.method": request.method,
        "url.path": request.url.path,
        "http.response.status_code": status_code,
        "event.duration": duration_ns,
    }
    user_agent = request.headers.get("user-agent")
    if user_agent:
        fields["user_agent.original"] = user_agent[:300]
    address = truncate_ip(request.client.host) if request.client else None
    if address:
        fields["client.address"] = address
    return fields


def _sanitize(value: Any) -> Any:
    if isinstance(value, dict):
        sanitized: dict[str, Any] = {}
        for key, item in value.items():
            lower_key = str(key).lower()
            if any(secret in lower_key for secret in _SECRET_KEYS):
                sanitized[key] = "[REDACTED]"
            else:
                sanitized[key] = _sanitize(item)
        return sanitized
    if isinstance(value, list):
        return [_sanitize(item) for item in value]
    if isinstance(value, tuple):
        return [_sanitize(item) for item in value]
    return value
