"""Synthetic helpers for the push and nudge tests."""
from __future__ import annotations
from datetime import UTC, datetime
import httpx
from app.models import PushDevice, PushOutbox
from app.services.notify import create_notification
NOW = datetime(2026, 6, 10, 12, 0, tzinfo=UTC)
TOKEN = "ExponentPushToken[abcdefghijklmnopqrstuv]"
def token(n: int) -> str:
    return f"ExponentPushToken[device{n:010d}xyz]"
def add_device(db, user, n=1, platform="ios"):  # type: ignore[no-untyped-def]
    device = PushDevice(user_id=user.id, expo_token=token(n), platform=platform, last_seen_at=NOW)
    db.add(device)
    db.commit()
    return device
def notify(db, user, title="Hello", **fields):  # type: ignore[no-untyped-def]
    note = create_notification(db, user.id, fields.pop("kind", "followup"), title, "body", now=fields.pop("now", NOW), **fields)
    db.commit()
    return note
def outbox(db, user=None):  # type: ignore[no-untyped-def]
    query = db.query(PushOutbox).order_by(PushOutbox.id)
    if user is not None:
        query = query.filter(PushOutbox.user_id == user.id)
    return query.all()
class Expo:
    """An httpx client backed by a MockTransport that records requests and answers from `handler`."""
    def __init__(self, handler=None):  # type: ignore[no-untyped-def]
        self.requests: list[httpx.Request] = []
        self.handler = handler or self.ok
        self.client = httpx.Client(transport=httpx.MockTransport(self._handle))
    def _handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.handler(request)
    @staticmethod
    def ok(request: httpx.Request) -> httpx.Response:
        import json
        messages = json.loads(request.content)
        return httpx.Response(200, json={"data": [{"status": "ok", "id": f"ticket-{m['to'][-6:]}"} for m in messages]})
