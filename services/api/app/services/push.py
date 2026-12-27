"""Expo push delivery (plan D6). The notifications table stays the source of truth: `enqueue_push` only writes
`push_outbox` rows, and the worker tasks `deliver_pushes` and `check_push_receipts` do all the sending.
Logs carry counts and error classes only. Push tokens are never logged and never put in span labels.
"""
from __future__ import annotations
import logging
import random
import re
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo
import httpx
from sqlalchemy.orm import Session
from app.core.config import settings
from app.models import Notification, NotificationSettings, PushDevice, PushOutbox
logger = logging.getLogger("skillradar.push")
TOKEN_RE = re.compile(r"^(ExponentPushToken|ExpoPushToken)\[[^\]\s]{8,200}\]$")
MAX_ACTIVE_DEVICES = 10
BATCH_SIZE = 100
RECEIPT_BATCH_SIZE = 1000
MAX_RETRIES = 5
BACKOFF = (timedelta(minutes=1), timedelta(minutes=5), timedelta(minutes=30), timedelta(hours=2), timedelta(hours=6))
JITTER = 0.2
RECEIPT_DELAY = timedelta(minutes=15)
MESSAGE_TTL = timedelta(hours=24)
HTTP_TIMEOUT = 20.0
DUE_LIMIT = 500
def is_valid_token(token: str) -> bool:
    return bool(TOKEN_RE.match(token))
def mask_token(token: str) -> str:
    """Only the last four characters of the inner token."""
    inner = token[token.index("[") + 1 : -1] if "[" in token else token
    return "…" + inner[-4:]
def backoff_delay(retry_number: int, rand: Callable[[], float] = random.random) -> timedelta:
    """Delay before retry `retry_number` (1 to 5): 1 min, 5 min, 30 min, 2 h, 6 h, each with +/-20% jitter."""
    base = BACKOFF[min(retry_number, len(BACKOFF)) - 1]
    return base * (1 + (rand() * 2 - 1) * JITTER)
def quiet_hours_end(now: datetime, cfg: NotificationSettings | None) -> datetime | None:
    """The end of the user's quiet hours when `now` falls inside them, else None."""
    if cfg is None or cfg.quiet_start is None or cfg.quiet_end is None or cfg.quiet_start == cfg.quiet_end:
        return None
    try:
        tz = ZoneInfo(cfg.timezone)
    except Exception:  # noqa: BLE001  (an unknown zone means no quiet hours rather than a stuck queue)
        return None
    local = now.astimezone(tz)
    start, end, current = cfg.quiet_start, cfg.quiet_end, local.time().replace(tzinfo=None)
    inside = start <= current < end if start < end else (current >= start or current < end)
    if not inside:
        return None
    end_local = datetime.combine(local.date(), end, tzinfo=tz)
    if end_local <= local:
        end_local += timedelta(days=1)
    return end_local.astimezone(UTC)
def _settings_for(db: Session, user_id: str) -> NotificationSettings | None:
    return db.query(NotificationSettings).filter(NotificationSettings.user_id == user_id).first()
def enqueue_push(db: Session, notification: Notification, now: datetime | None = None) -> int:
    """Queue one outbox row per active device. Never sends. Returns the number of rows queued."""
    if not settings.push_enabled:
        return 0
    cfg = _settings_for(db, notification.user_id)
    if cfg is not None and cfg.push_enabled is False:
        return 0
    now = now or datetime.now(UTC)
    devices = db.query(PushDevice).filter(PushDevice.user_id == notification.user_id, PushDevice.disabled_at.is_(None)).order_by(PushDevice.id).all()
    for device in devices:
        db.add(PushOutbox(user_id=notification.user_id, notification_id=notification.id, device_id=device.id, status="pending", next_attempt_at=now, created_at=now))
    if devices:
        db.flush()
    return len(devices)
def _headers() -> dict[str, str]:
    headers = {"Accept": "application/json", "Content-Type": "application/json", "User-Agent": "SkillRadar-push/1.0"}
    if settings.expo_access_token:
        headers["Authorization"] = f"Bearer {settings.expo_access_token}"
    return headers
def _receipts_url() -> str:
    url = settings.expo_push_url
    return url[: -len("/send")] + "/getReceipts" if url.endswith("/send") else url.rstrip("/") + "/getReceipts"
def _disable(device: PushDevice, now: datetime) -> None:
    device.disabled_at = now
    device.failure_count = (device.failure_count or 0) + 1
def _fail(row: PushOutbox, error_class: str, now: datetime, rand: Callable[[], float], retry: bool) -> str:
    row.last_error_class = error_class[:60]
    if retry and row.attempts < MAX_RETRIES:
        row.attempts += 1
        row.next_attempt_at = now + backoff_delay(row.attempts, rand)
        return "retry"
    row.status = "dead"
    return "dead"
def _message(token: str, notification: Notification) -> dict[str, Any]:
    data: dict[str, Any] = {"notification_id": notification.id, "kind": notification.kind}
    if notification.link:
        data["link"] = notification.link
    return {"to": token, "title": notification.title, "body": notification.body or "", "data": data, "ttl": int(MESSAGE_TTL.total_seconds()), "sound": "default"}
def deliver_pushes(db: Session, now: datetime | None = None, client: httpx.Client | None = None, rand: Callable[[], float] = random.random) -> dict[str, int]:
    """Send due pending messages. Retries only on network errors, 429 and 5xx (backoff in `backoff_delay`)."""
    now = now or datetime.now(UTC)
    stats = {"sent": 0, "retried": 0, "dead": 0, "expired": 0, "deferred": 0, "disabled": 0}
    if not settings.push_enabled:
        return stats
    rows = (
        db.query(PushOutbox).filter(PushOutbox.status == "pending", PushOutbox.next_attempt_at <= now)
        .order_by(PushOutbox.next_attempt_at, PushOutbox.id).limit(DUE_LIMIT).all()
    )
    if not rows:
        return stats
    devices = {d.id: d for d in db.query(PushDevice).filter(PushDevice.id.in_({r.device_id for r in rows})).all()}
    notes = {n.id: n for n in db.query(Notification).filter(Notification.id.in_({r.notification_id for r in rows})).all()}
    cfgs = {c.user_id: c for c in db.query(NotificationSettings).filter(NotificationSettings.user_id.in_({r.user_id for r in rows})).all()}
    ready: list[tuple[PushOutbox, PushDevice, Notification]] = []
    for row in rows:
        device, note, cfg = devices.get(row.device_id), notes.get(row.notification_id), cfgs.get(row.user_id)
        if now - row.created_at > MESSAGE_TTL:
            row.status, row.last_error_class = "expired", "Expired"
            stats["expired"] += 1
        elif device is None or note is None or device.disabled_at is not None or (cfg is not None and cfg.push_enabled is False):
            row.status, row.last_error_class = "dead", "DeviceUnavailable"
            stats["dead"] += 1
        elif (quiet_end := quiet_hours_end(now, cfg)) is not None:
            row.next_attempt_at = quiet_end
            stats["deferred"] += 1
        else:
            ready.append((row, device, note))
    if ready:
        own_client = client is None
        http = client or httpx.Client(timeout=HTTP_TIMEOUT)
        try:
            for start in range(0, len(ready), BATCH_SIZE):
                _send_batch(http, ready[start : start + BATCH_SIZE], now, rand, stats)
        finally:
            if own_client:
                http.close()
    db.commit()
    if any(stats.values()):
        logger.info("push delivery", extra={"ecs": {"event.action": "push.deliver", **{f"skillradar.{k}": v for k, v in stats.items()}}})
    return stats
def _send_batch(http: httpx.Client, batch: list[tuple[PushOutbox, PushDevice, Notification]], now: datetime, rand: Callable[[], float], stats: dict[str, int]) -> None:
    def fail_all(error_class: str, retry: bool) -> None:
        for row, _device, _note in batch:
            outcome = _fail(row, error_class, now, rand, retry)
            stats["retried" if outcome == "retry" else "dead"] += 1
    try:
        response = http.post(settings.expo_push_url, json=[_message(d.expo_token, n) for _r, d, n in batch], headers=_headers())
    except httpx.HTTPError as exc:
        fail_all(type(exc).__name__, True)
        return
    if response.status_code == 429 or response.status_code >= 500:
        fail_all(f"HTTP_{response.status_code}", True)
        return
    if response.status_code >= 400:
        fail_all(f"HTTP_{response.status_code}", False)
        return
    try:
        tickets = response.json()["data"]
        if not isinstance(tickets, list) or len(tickets) != len(batch):
            raise ValueError("ticket count")
    except (ValueError, KeyError, TypeError):
        fail_all("BadResponse", True)
        return
    for (row, device, _note), ticket in zip(batch, tickets, strict=True):
        ticket = ticket if isinstance(ticket, dict) else {}
        if ticket.get("status") == "ok" and ticket.get("id"):
            row.status, row.ticket_id, row.sent_at = "sent", str(ticket["id"])[:100], now
            if row.last_error_class != "MessageRateExceeded":  # that marker limits receipt re-queues to one
                row.last_error_class = None
            device.failure_count = 0
            stats["sent"] += 1
            continue
        error = (ticket.get("details") or {}).get("error") if isinstance(ticket.get("details"), dict) else None
        row.status, row.last_error_class = "dead", str(error or "TicketError")[:60]
        stats["dead"] += 1
        if error == "DeviceNotRegistered":
            _disable(device, now)
            stats["disabled"] += 1
def check_receipts(db: Session, now: datetime | None = None, client: httpx.Client | None = None, rand: Callable[[], float] = random.random) -> dict[str, int]:
    """Read receipts of messages sent at least 15 minutes ago (up to 1000 ids per call)."""
    now = now or datetime.now(UTC)
    stats = {"ok": 0, "dead": 0, "requeued": 0, "expired": 0, "disabled": 0}
    if not settings.push_enabled:
        return stats
    rows = (
        db.query(PushOutbox).filter(PushOutbox.status == "sent", PushOutbox.receipt_checked_at.is_(None), PushOutbox.ticket_id.is_not(None), PushOutbox.sent_at <= now - RECEIPT_DELAY)
        .order_by(PushOutbox.id).limit(RECEIPT_BATCH_SIZE * 5).all()
    )
    if not rows:
        return stats
    devices = {d.id: d for d in db.query(PushDevice).filter(PushDevice.id.in_({r.device_id for r in rows})).all()}
    own_client = client is None
    http = client or httpx.Client(timeout=HTTP_TIMEOUT)
    try:
        for start in range(0, len(rows), RECEIPT_BATCH_SIZE):
            chunk = rows[start : start + RECEIPT_BATCH_SIZE]
            try:
                response = http.post(_receipts_url(), json={"ids": [r.ticket_id for r in chunk]}, headers=_headers())
                receipts = response.json()["data"] if response.status_code == 200 else None
            except (httpx.HTTPError, ValueError, KeyError, TypeError):
                receipts = None
            receipts = receipts if isinstance(receipts, dict) else {}
            for row in chunk:
                receipt = receipts.get(row.ticket_id)
                if not isinstance(receipt, dict):
                    if now - row.sent_at > MESSAGE_TTL:
                        row.status, row.last_error_class = "expired", "NoReceipt"
                        stats["expired"] += 1
                    continue
                if receipt.get("status") == "ok":
                    row.receipt_checked_at = now
                    stats["ok"] += 1
                    continue
                details = receipt.get("details") if isinstance(receipt.get("details"), dict) else {}
                error = str(details.get("error") or "ReceiptError")[:60]
                device = devices.get(row.device_id)
                if error == "DeviceNotRegistered" and device is not None:
                    _disable(device, now)
                    stats["disabled"] += 1
                if error == "MessageRateExceeded" and row.last_error_class != "MessageRateExceeded":
                    row.status, row.last_error_class, row.ticket_id, row.sent_at = "pending", error, None, None
                    row.attempts += 1
                    row.next_attempt_at = now + backoff_delay(row.attempts, rand)
                    stats["requeued"] += 1
                else:
                    row.status, row.last_error_class, row.receipt_checked_at = "dead", error, now
                    stats["dead"] += 1
    finally:
        if own_client:
            http.close()
    db.commit()
    if any(stats.values()):
        logger.info("push receipts", extra={"ecs": {"event.action": "push.receipts", **{f"skillradar.{k}": v for k, v in stats.items()}}})
    return stats
