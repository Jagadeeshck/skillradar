from __future__ import annotations
from app.models import CompanyBoard
from app.services.ingestion import scheduler
def _board(db, **fields):
    board = CompanyBoard(**{"provider": "greenhouse", "board_id": "acme", "company_name": "Acme", "enabled": False, "origin": "discovered", "review_status": "pending", **fields})
    db.add(board)
    db.commit()
    return board
def test_admin_only_routes(raw_client, make_user, auth_headers, db_session) -> None:
    board = _board(db_session)
    seeker = auth_headers(make_user("job_seeker"))
    for method, path in (("get", "/admin/discovered-boards"), ("post", f"/admin/discovered-boards/{board.id}/approve"), ("post", f"/admin/discovered-boards/{board.id}/reject")):
        assert getattr(raw_client, method)(path).status_code == 401
        assert getattr(raw_client, method)(path, headers=seeker).status_code == 403
    assert raw_client.get("/jobs/web-discovery/settings", headers=auth_headers(make_user("admin"))).status_code == 403
def test_list_shows_only_pending_discovered(admin_client, db_session) -> None:
    _board(db_session)
    _board(db_session, board_id="done", review_status="approved")
    _board(db_session, board_id="reg", origin="registry", review_status="pending")
    assert [b["board_id"] for b in admin_client.get("/admin/discovered-boards").json()] == ["acme"]
def test_approve_requires_public_probe(admin_client, db_session, monkeypatch) -> None:
    board = _board(db_session)
    monkeypatch.setattr("app.api.web_discovery.probe_board", lambda provider, board_id: ("empty", 0))
    assert admin_client.post(f"/admin/discovered-boards/{board.id}/approve").status_code == 409
    db_session.refresh(board)
    assert board.enabled is False and board.review_status == "pending"
    monkeypatch.setattr("app.api.web_discovery.probe_board", lambda provider, board_id: ("public", 4))
    body = admin_client.post(f"/admin/discovered-boards/{board.id}/approve").json()
    assert body["enabled"] is True and body["review_status"] == "approved"
def test_reject_keeps_board_disabled(admin_client, db_session) -> None:
    board = _board(db_session)
    body = admin_client.post(f"/admin/discovered-boards/{board.id}/reject").json()
    assert body["enabled"] is False and body["review_status"] == "rejected"
    assert admin_client.post("/admin/discovered-boards/9999/approve").status_code == 404
def test_company_board_patch_cannot_enable_pending_board(admin_client, db_session) -> None:
    board = _board(db_session)
    assert admin_client.patch(f"/admin/company-boards/{board.id}", json={"enabled": True}).status_code == 409
    db_session.refresh(board)
    assert board.enabled is False
def test_scheduler_skips_unapproved_boards(db_session, monkeypatch) -> None:
    _board(db_session, enabled=True)
    seen: list = []
    monkeypatch.setattr(scheduler, "_sleep", lambda seconds: None)
    monkeypatch.setattr(scheduler, "seed_if_empty", lambda db: 0)
    monkeypatch.setattr(scheduler, "adzuna_configured", lambda: False)
    monkeypatch.setattr(scheduler, "_acquire_lock", lambda: True)
    monkeypatch.setattr(scheduler, "run_ingestion", lambda db, source, config: seen.append(config))
    scheduler.run_scheduled_ingestion(db_session)
    assert seen == []
