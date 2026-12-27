from __future__ import annotations
import json
import logging
from datetime import time, timedelta
import httpx
import pytest
from push_helpers import NOW, TOKEN, Expo, add_device, notify, outbox, token
from app.core.config import settings
from app.models import Notification, NotificationSettings, PushDevice
from app.services import push
from app.services.notify import create_notification
def half() -> float:
    return 0.5  # jitter factor exactly 1.0
@pytest.fixture(autouse=True)
def _push_on(monkeypatch):
    monkeypatch.setattr(settings, "push_enabled", True)
    monkeypatch.setattr(settings, "expo_access_token", "")
def test_token_validation():
    assert push.is_valid_token(TOKEN) and push.is_valid_token("ExpoPushToken[abcdefgh]")
    for bad in ("", "ExponentPushToken[short]", "ExponentPushToken[has space inside]", "abc", "ExponentPushToken[abcdefgh] x"):
        assert not push.is_valid_token(bad)
    assert push.mask_token(TOKEN) == "…stuv" and TOKEN not in push.mask_token(TOKEN)
def test_no_devices_means_no_rows_and_no_network(db_session, make_user):
    user = make_user("job_seeker")
    notify(db_session, user)
    expo = Expo()
    assert outbox(db_session) == []
    assert push.deliver_pushes(db_session, NOW, expo.client)["sent"] == 0
    assert expo.requests == []
def test_enqueue_writes_one_row_per_active_device_and_never_sends(db_session, make_user):
    user = make_user("job_seeker")
    add_device(db_session, user, 1)
    add_device(db_session, user, 2)
    disabled = add_device(db_session, user, 3)
    disabled.disabled_at = NOW
    db_session.commit()
    notify(db_session, user)
    assert [r.status for r in outbox(db_session)] == ["pending", "pending"]
def test_push_switches_stop_enqueue(db_session, make_user, monkeypatch):
    user = make_user("job_seeker")
    add_device(db_session, user)
    db_session.add(NotificationSettings(user_id=user.id, push_enabled=False))
    db_session.commit()
    notify(db_session, user)
    assert outbox(db_session) == []
    db_session.query(NotificationSettings).delete()
    db_session.commit()
    monkeypatch.setattr(settings, "push_enabled", False)
    notify(db_session, user, title="second")
    assert outbox(db_session) == []
def test_delivery_batches_100_and_marks_sent(db_session, make_user):
    user = make_user("job_seeker")
    add_device(db_session, user)
    for i in range(205):
        notify(db_session, user, title=f"n{i}")
    expo = Expo()
    stats = push.deliver_pushes(db_session, NOW, expo.client)
    assert stats["sent"] == 205
    assert [len(json.loads(r.content)) for r in expo.requests] == [100, 100, 5]
    rows = outbox(db_session)
    assert all(r.status == "sent" and r.ticket_id and r.sent_at for r in rows)
    message = json.loads(expo.requests[0].content)[0]
    assert message["ttl"] == 86400 and message["to"] == token(1)
    assert "authorization" not in expo.requests[0].headers
def test_access_token_header_only_when_set(db_session, make_user, monkeypatch):
    user = make_user("job_seeker")
    add_device(db_session, user)
    notify(db_session, user)
    monkeypatch.setattr(settings, "expo_access_token", "secret-access")
    expo = Expo()
    push.deliver_pushes(db_session, NOW, expo.client)
    assert expo.requests[0].headers["authorization"] == "Bearer secret-access"
def test_backoff_schedule_with_fixed_random_and_dead_after_five_retries(db_session, make_user):
    user = make_user("job_seeker")
    add_device(db_session, user)
    notify(db_session, user)
    expo = Expo(lambda request: httpx.Response(503))
    clock = NOW
    delays = []
    for _ in range(5):
        push.deliver_pushes(db_session, clock, expo.client, half)
        row = outbox(db_session)[0]
        assert row.status == "pending" and row.last_error_class == "HTTP_503"
        delays.append(row.next_attempt_at - clock)
        clock = row.next_attempt_at
    assert delays == [timedelta(minutes=1), timedelta(minutes=5), timedelta(minutes=30), timedelta(hours=2), timedelta(hours=6)]
    push.deliver_pushes(db_session, clock, expo.client, half)
    assert outbox(db_session)[0].status == "dead" and len(expo.requests) == 6
def test_jitter_is_within_20_percent():
    low, high = push.backoff_delay(2, lambda: 0.0), push.backoff_delay(2, lambda: 0.999999)
    assert low == timedelta(minutes=4) and timedelta(minutes=6) >= high > timedelta(minutes=5.9)
def test_not_due_rows_are_not_sent(db_session, make_user):
    user = make_user("job_seeker")
    add_device(db_session, user)
    notify(db_session, user)
    expo = Expo(lambda request: httpx.Response(429))
    push.deliver_pushes(db_session, NOW, expo.client, half)
    assert push.deliver_pushes(db_session, NOW + timedelta(seconds=30), expo.client, half)["retried"] == 0
    assert len(expo.requests) == 1
def test_network_error_retries(db_session, make_user):
    user = make_user("job_seeker")
    add_device(db_session, user)
    notify(db_session, user)
    def boom(request):
        raise httpx.ConnectError("down")
    push.deliver_pushes(db_session, NOW, Expo(boom).client, half)
    row = outbox(db_session)[0]
    assert row.status == "pending" and row.attempts == 1 and row.last_error_class == "ConnectError"
def test_4xx_is_dead_without_retry(db_session, make_user):
    user = make_user("job_seeker")
    add_device(db_session, user)
    notify(db_session, user)
    expo = Expo(lambda request: httpx.Response(400, json={"errors": []}))
    assert push.deliver_pushes(db_session, NOW, expo.client)["dead"] == 1
    row = outbox(db_session)[0]
    assert row.status == "dead" and row.last_error_class == "HTTP_400" and row.attempts == 0
def test_device_not_registered_disables_the_device(db_session, make_user):
    user = make_user("job_seeker")
    device = add_device(db_session, user)
    notify(db_session, user)
    expo = Expo(lambda request: httpx.Response(200, json={"data": [{"status": "error", "message": "x", "details": {"error": "DeviceNotRegistered"}}]}))
    assert push.deliver_pushes(db_session, NOW, expo.client)["disabled"] == 1
    db_session.refresh(device)
    assert device.disabled_at is not None
    assert outbox(db_session)[0].status == "dead" and outbox(db_session)[0].last_error_class == "DeviceNotRegistered"
    notify(db_session, user, title="later")
    assert len(outbox(db_session)) == 1  # a disabled device gets nothing new
def test_other_ticket_errors_are_dead(db_session, make_user):
    user = make_user("job_seeker")
    add_device(db_session, user)
    notify(db_session, user)
    expo = Expo(lambda request: httpx.Response(200, json={"data": [{"status": "error", "details": {"error": "MessageTooBig"}}]}))
    push.deliver_pushes(db_session, NOW, expo.client)
    assert outbox(db_session)[0].last_error_class == "MessageTooBig" and outbox(db_session)[0].status == "dead"
def _sent(db_session, make_user, count=1):
    user = make_user("job_seeker")
    device = add_device(db_session, user)
    for i in range(count):
        notify(db_session, user, title=f"n{i}")
    push.deliver_pushes(db_session, NOW, Expo().client)
    return user, device
def test_receipts_wait_15_minutes_then_confirm(db_session, make_user):
    _user, _device = _sent(db_session, make_user)
    expo = Expo(lambda request: httpx.Response(200, json={"data": {outbox(db_session)[0].ticket_id: {"status": "ok"}}}))
    assert push.check_receipts(db_session, NOW + timedelta(minutes=14), expo.client) == {"ok": 0, "dead": 0, "requeued": 0, "expired": 0, "disabled": 0}
    assert expo.requests == []
    assert push.check_receipts(db_session, NOW + timedelta(minutes=16), expo.client)["ok"] == 1
    assert expo.requests[0].url.path.endswith("/getReceipts")
    assert push.check_receipts(db_session, NOW + timedelta(minutes=30), expo.client)["ok"] == 0
    assert len(expo.requests) == 1
def test_receipt_device_not_registered_disables(db_session, make_user):
    _user, device = _sent(db_session, make_user)
    ticket = outbox(db_session)[0].ticket_id
    expo = Expo(lambda request: httpx.Response(200, json={"data": {ticket: {"status": "error", "details": {"error": "DeviceNotRegistered"}}}}))
    assert push.check_receipts(db_session, NOW + timedelta(minutes=20), expo.client)["disabled"] == 1
    db_session.refresh(device)
    assert device.disabled_at is not None and outbox(db_session)[0].status == "dead"
def test_receipt_rate_exceeded_requeues_once(db_session, make_user):
    _sent(db_session, make_user)
    def limited(request):
        ids = json.loads(request.content)["ids"]
        return httpx.Response(200, json={"data": {i: {"status": "error", "details": {"error": "MessageRateExceeded"}} for i in ids}})
    first = push.check_receipts(db_session, NOW + timedelta(minutes=20), Expo(limited).client, half)
    row = outbox(db_session)[0]
    assert first["requeued"] == 1 and row.status == "pending" and row.next_attempt_at == NOW + timedelta(minutes=21)
    push.deliver_pushes(db_session, row.next_attempt_at, Expo().client)
    assert push.check_receipts(db_session, NOW + timedelta(minutes=60), Expo(limited).client, half)["dead"] == 1
def test_receipt_ids_are_chunked_to_1000(db_session, make_user):
    user = make_user("job_seeker")
    device = add_device(db_session, user)
    for i in range(1005):
        note = Notification(user_id=user.id, kind="followup", title=f"t{i}")
        db_session.add(note)
        db_session.flush()
        db_session.add(push.PushOutbox(user_id=user.id, notification_id=note.id, device_id=device.id, status="sent", ticket_id=f"t-{i}", sent_at=NOW, created_at=NOW, next_attempt_at=NOW))
    db_session.commit()
    expo = Expo(lambda request: httpx.Response(200, json={"data": {}}))
    push.check_receipts(db_session, NOW + timedelta(minutes=20), expo.client)
    assert [len(json.loads(r.content)["ids"]) for r in expo.requests] == [1000, 5]
def test_sent_without_receipt_expires_after_24_hours(db_session, make_user):
    _sent(db_session, make_user)
    expo = Expo(lambda request: httpx.Response(200, json={"data": {}}))
    push.check_receipts(db_session, NOW + timedelta(hours=1), expo.client)
    assert outbox(db_session)[0].status == "sent"
    assert push.check_receipts(db_session, NOW + timedelta(hours=25), expo.client)["expired"] == 1
    assert outbox(db_session)[0].status == "expired"
def _quiet(db_session, user, start, end, tz="Europe/London"):
    db_session.add(NotificationSettings(user_id=user.id, quiet_start=start, quiet_end=end, timezone=tz))
    db_session.commit()
def test_quiet_hours_defer_to_the_end_in_the_users_timezone(db_session, make_user):
    user = make_user("job_seeker")
    add_device(db_session, user)
    _quiet(db_session, user, time(22, 0), time(8, 0), "America/New_York")  # NOW 12:00 UTC = 08:00 EDT: just ended
    notify(db_session, user)
    expo = Expo()
    assert push.deliver_pushes(db_session, NOW, expo.client)["sent"] == 1
    late = NOW.replace(hour=3)  # 23:00 EDT the day before: inside quiet hours
    notify(db_session, user, title="late", now=late)
    stats = push.deliver_pushes(db_session, late, expo.client)
    row = outbox(db_session)[-1]
    assert stats["deferred"] == 1 and row.status == "pending" and row.next_attempt_at == NOW  # 08:00 EDT = 12:00 UTC
    assert len(expo.requests) == 1
def test_quiet_hours_same_day_window_and_defer_not_drop(db_session, make_user):
    user = make_user("job_seeker")
    _quiet(db_session, user, time(12, 0), time(14, 0))  # London 13:00 inside at NOW (BST)
    assert push.quiet_hours_end(NOW, db_session.query(NotificationSettings).one()) == NOW.replace(hour=13)
    assert push.quiet_hours_end(NOW.replace(hour=14), db_session.query(NotificationSettings).one()) is None
def test_messages_older_than_24_hours_are_dropped_at_send_time(db_session, make_user):
    user = make_user("job_seeker")
    add_device(db_session, user)
    notify(db_session, user)
    expo = Expo()
    stats = push.deliver_pushes(db_session, NOW + timedelta(hours=25), expo.client)
    assert stats["expired"] == 1 and expo.requests == [] and outbox(db_session)[0].status == "expired"
def test_push_disabled_switch_sends_nothing(db_session, make_user, monkeypatch):
    user = make_user("job_seeker")
    add_device(db_session, user)
    notify(db_session, user)
    monkeypatch.setattr(settings, "push_enabled", False)
    expo = Expo()
    push.deliver_pushes(db_session, NOW, expo.client)
    push.check_receipts(db_session, NOW + timedelta(hours=1), expo.client)
    assert expo.requests == [] and outbox(db_session)[0].status == "pending"
def test_token_never_appears_in_logs(db_session, make_user, caplog):
    caplog.set_level(logging.DEBUG)
    user = make_user("job_seeker")
    add_device(db_session, user)
    notify(db_session, user)
    push.deliver_pushes(db_session, NOW, Expo(lambda r: httpx.Response(503)).client, half)
    push.deliver_pushes(db_session, NOW + timedelta(hours=1), Expo(lambda r: httpx.Response(200, json={"data": [{"status": "ok", "id": "t1"}]})).client)
    push.check_receipts(db_session, NOW + timedelta(hours=3), Expo(lambda r: httpx.Response(200, json={"data": {}})).client)
    assert caplog.records
    for record in caplog.records:
        assert "device0000000001xyz" not in record.getMessage() and "device0000000001xyz" not in str(getattr(record, "ecs", ""))
def test_create_notification_dedupes_and_respects_kind_and_in_app_switches(db_session, make_user):
    user = make_user("job_seeker")
    first = create_notification(db_session, user.id, "followup", "A", dedupe_key="k:1", link="/applications")
    assert first is not None and first.link == "/applications"
    assert create_notification(db_session, user.id, "followup", "A again", dedupe_key="k:1") is None
    assert create_notification(db_session, user.id, "followup", "B", dedupe_key="k:2") is not None
    other = make_user("job_seeker")
    assert create_notification(db_session, other.id, "followup", "A", dedupe_key="k:1") is not None  # keys are per user
    db_session.add(NotificationSettings(user_id=user.id, kinds={"near_miss": False}, in_app_enabled=False))
    db_session.commit()
    assert create_notification(db_session, user.id, "near_miss", "x") is None
    hidden = create_notification(db_session, user.id, "followup", "quiet", dedupe_key="k:3")
    assert hidden is not None and hidden.read_at is not None
