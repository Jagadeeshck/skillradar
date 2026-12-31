"""Browser extension API (plan D4).
JWT job-seeker routes create pairing codes and list or revoke extension tokens. The extension itself uses only the
`/extension` routes with its scoped token: read approved packs, download the pack CV, report "applied" for an approved
pack. It cannot approve, dismiss, edit or read anything else. Nothing here submits to an employer.
Logs carry hashed ids and counts only, never codes, tokens, CV text or answers.
"""
from __future__ import annotations
import logging
import secrets
from datetime import timedelta
from typing import Any, Literal
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy.orm import Session
from app.core import extension_auth
from app.core.apm import set_transaction_name
from app.core.auth import require_role
from app.core.extension_auth import ExtensionAuth, require_extension_auth, require_extension_token
from app.core.rate_limit import failures_reached, record_failure
from app.db.session import get_db
from app.models import ExtensionPairing, ExtensionToken, ResumeDocument, User
from app.schemas.extension import (
    ExtensionApplied,
    ExtensionMe,
    ExtensionPack,
    ExtensionPackSummary,
    ExtensionPairingCode,
    ExtensionPairRequest,
    ExtensionPairResponse,
    ExtensionTokenRead,
)
from app.services import agent_queue
from app.services.apm_observability import stable_hash
from app.services.ats_detect import apply_route
from app.services.resume_render import render_docx, render_pdf
from app.services.resume_source import load_source_content
logger = logging.getLogger("skillradar.extension")
CODE_ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"  # Crockford base32
CODE_LENGTH = 10
CODE_TTL = timedelta(seconds=120)
MAX_LIVE_CODES = 5
PAIR_FAILURES_PER_MINUTE = 5
_MEDIA = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}
extension_tokens_router = APIRouter(prefix="/agent/extension", tags=["extension"], dependencies=[Depends(require_role("job_seeker"))])
extension_router = APIRouter(prefix="/extension", tags=["extension"])
_seeker = Depends(require_role("job_seeker"))
def _log(action: str, user: User | None = None, **fields: Any) -> None:
    ecs: dict[str, Any] = {"event.action": action, **fields}
    if user is not None:
        ecs["skillradar.user_hash"] = stable_hash(user.id)
    logger.info(action.replace(".", " ").replace("_", " "), extra={"ecs": ecs})
def normalise_code(value: str) -> str:
    code = "".join(ch for ch in value.upper() if ch.isalnum())
    return code.translate(str.maketrans({"I": "1", "L": "1", "O": "0", "U": "V"}))
# ---------------------------------------------------- JWT routes (web app)
@extension_tokens_router.post("/pairing-codes", response_model=ExtensionPairingCode, status_code=status.HTTP_201_CREATED)
def create_pairing_code(db: Session = Depends(get_db), user: User = _seeker) -> ExtensionPairingCode:
    set_transaction_name("skillradar.extension.pairing_code")
    now = extension_auth.utcnow()
    live = db.query(ExtensionPairing).filter(ExtensionPairing.user_id == user.id, ExtensionPairing.used_at.is_(None), ExtensionPairing.expires_at > now).count()
    if live >= MAX_LIVE_CODES:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="too_many_pairing_codes")
    code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))
    expires_at = now + CODE_TTL
    db.add(ExtensionPairing(user_id=user.id, code_hash=extension_auth.sha256_hex(code), expires_at=expires_at))
    db.commit()
    _log("extension.pairing_code_created", user)
    return ExtensionPairingCode(code=code, expires_at=expires_at, expires_in=int(CODE_TTL.total_seconds()))
@extension_tokens_router.get("/tokens", response_model=list[ExtensionTokenRead])
def list_tokens(db: Session = Depends(get_db), user: User = _seeker) -> list[ExtensionToken]:
    now = extension_auth.utcnow()
    return (
        db.query(ExtensionToken)
        .filter(ExtensionToken.user_id == user.id, ExtensionToken.revoked_at.is_(None), ExtensionToken.expires_at > now)
        .order_by(ExtensionToken.created_at.desc(), ExtensionToken.id.desc())
        .all()
    )
@extension_tokens_router.delete("/tokens/{token_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_token(token_id: int, db: Session = Depends(get_db), user: User = _seeker) -> Response:
    row = db.query(ExtensionToken).filter(ExtensionToken.id == token_id, ExtensionToken.user_id == user.id, ExtensionToken.revoked_at.is_(None)).first()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Token not found")
    row.revoked_at = extension_auth.utcnow()
    db.commit()
    _log("extension.token_revoked", user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
# ------------------------------------------------ extension routes (skx_ token)
@extension_router.post("/pair", response_model=ExtensionPairResponse)
def pair(payload: ExtensionPairRequest, request: Request, db: Session = Depends(get_db)) -> ExtensionPairResponse:
    set_transaction_name("skillradar.extension.pair")
    if failures_reached(request, "extpair", PAIR_FAILURES_PER_MINUTE):
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Too many attempts. Try again later.", headers={"Retry-After": "60"})
    now = extension_auth.utcnow()
    code = normalise_code(payload.code)
    pairing = None
    if len(code) == CODE_LENGTH:
        pairing = (
            db.query(ExtensionPairing)
            .filter(ExtensionPairing.code_hash == extension_auth.sha256_hex(code), ExtensionPairing.used_at.is_(None), ExtensionPairing.expires_at > now)
            .with_for_update()
            .first()
        )
    user = db.get(User, pairing.user_id) if pairing is not None else None
    if pairing is None or user is None or user.role != "job_seeker":
        record_failure(request, "extpair")
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="invalid_pairing_code")
    pairing.used_at = now
    token = extension_auth.new_token()
    expires_at = now + extension_auth.TOKEN_TTL
    name = " ".join((payload.name or "").split())[:60] or "Browser extension"
    db.add(ExtensionToken(user_id=user.id, token_hash=extension_auth.sha256_hex(token), name=name, expires_at=expires_at))
    db.commit()
    _log("extension.paired", user)
    return ExtensionPairResponse(token=token, expires_at=expires_at)
@extension_router.get("/me", response_model=ExtensionMe)
def me(auth: ExtensionAuth = Depends(require_extension_auth)) -> ExtensionMe:
    return ExtensionMe(display_name=auth.user.display_name, token_expires_at=auth.token.expires_at)
@extension_router.post("/revoke", status_code=status.HTTP_204_NO_CONTENT)
def revoke_own_token(auth: ExtensionAuth = Depends(require_extension_auth), db: Session = Depends(get_db)) -> Response:
    """The extension's Disconnect: revokes only the presented token. A repeat call is 401 through the auth dependency."""
    set_transaction_name("skillradar.extension.revoke")
    row = db.get(ExtensionToken, auth.token.id)
    if row is not None and row.revoked_at is None:
        row.revoked_at = extension_auth.utcnow()
        db.commit()
    _log("extension.token_self_revoked", auth.user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
def _job_view(item: Any) -> dict[str, Any]:
    job = item.job
    return {"title": job.title, "company": job.company.name if job.company else None, "apply_url": job.apply_url, "ats": apply_route(job.apply_url)["ats"]}
def _approved_item(db: Session, user: User, item_id: int):  # type: ignore[no-untyped-def]
    """Only approved, not yet applied items are visible to the extension; everything else is a 404."""
    item = agent_queue.get_item(db, user, item_id)
    if item.status != "approved":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item not found")
    return item
def _cv_document(db: Session, user: User, item) -> ResumeDocument | None:  # type: ignore[no-untyped-def]
    if item.pack is None or item.pack.resume_document_id is None:
        return None
    return db.query(ResumeDocument).filter(ResumeDocument.id == item.pack.resume_document_id, ResumeDocument.user_id == user.id).first()
def _profile(db: Session, user: User) -> dict[str, Any]:
    source = load_source_content(db, user)
    contact = (source[0] if source else {}).get("contact") or {}
    full_name = " ".join(str(contact.get("name") or user.display_name or "").split()) or None
    parts = full_name.split(" ") if full_name else []
    place = [p.strip() for p in str(contact.get("location") or "").split(",") if p.strip()]
    return {
        "first_name": parts[0] if parts else None,
        "last_name": " ".join(parts[1:]) or None,
        "full_name": full_name,
        "email": str(contact.get("email") or user.email or "") or None,
        "phone": str(contact.get("phone") or "") or None,
        "city": place[0] if place else None,
        "country": place[-1] if len(place) > 1 else None,
        "links": [str(x) for x in contact.get("links") or [] if str(x).strip()],
    }
@extension_router.get("/packs", response_model=list[ExtensionPackSummary])
def list_packs(db: Session = Depends(get_db), user: User = Depends(require_extension_token)) -> list[dict[str, Any]]:
    items = agent_queue.list_items(db, user, "approved")
    return [{"id": i.id, "job": _job_view(i), "approved_at": i.decided_at, "has_cv": _cv_document(db, user, i) is not None} for i in items]
@extension_router.get("/packs/{item_id}", response_model=ExtensionPack)
def get_pack(item_id: int, db: Session = Depends(get_db), user: User = Depends(require_extension_token)) -> dict[str, Any]:
    set_transaction_name("skillradar.extension.pack")
    item = _approved_item(db, user, item_id)
    pack = item.pack
    answers = [
        {"key": a["key"], "label": a.get("label") or a["key"], "answer": str(a["answer"]), "suggested": bool(a.get("suggested")), "approved": bool(a.get("approved"))}
        for a in (pack.screening_answers if pack else []) or []
        if a.get("answer") and not a.get("needs_input")
    ]
    cover_letter = str(((pack.cover_letter if pack else None) or {}).get("body") or "")
    has_cv = _cv_document(db, user, item) is not None
    _log("extension.pack_read", user, **{"skillradar.item_hash": stable_hash(item.id), "skillradar.answer_count": len(answers)})
    return {
        "id": item.id,
        "profile": _profile(db, user),
        "answers": answers,
        "cover_letter": cover_letter,
        "job": _job_view(item),
        "cv": {"available": has_cv, "filename": f"skillradar-cv-{item.id}.pdf" if has_cv else None, "formats": ["pdf", "docx"] if has_cv else []},
    }
@extension_router.get("/packs/{item_id}/cv")
def get_cv(
    item_id: int,
    file_format: Literal["pdf", "docx"] = Query(default="pdf", alias="format"),
    db: Session = Depends(get_db),
    user: User = Depends(require_extension_token),
) -> Response:
    set_transaction_name("skillradar.extension.cv")
    item = _approved_item(db, user, item_id)
    document = _cv_document(db, user, item)
    if document is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No CV for this pack")
    data = render_docx(document.content, document.variant) if file_format == "docx" else render_pdf(document.content, document.variant)
    _log("extension.cv_downloaded", user, **{"skillradar.item_hash": stable_hash(item.id), "skillradar.format": file_format, "skillradar.bytes": len(data)})
    return Response(
        content=data,
        media_type=_MEDIA[file_format],
        headers={
            "Content-Disposition": f'attachment; filename="skillradar-cv-{int(item.id)}.{file_format}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )
@extension_router.post("/packs/{item_id}/applied", response_model=ExtensionApplied)
def mark_applied(item_id: int, db: Session = Depends(get_db), user: User = Depends(require_extension_token)) -> dict[str, Any]:
    set_transaction_name("skillradar.extension.applied")
    item = agent_queue.get_item(db, user, item_id)
    agent_queue.mark_applied(db, user, item)  # 409 unless approved
    return {"id": item.id, "status": item.status}
