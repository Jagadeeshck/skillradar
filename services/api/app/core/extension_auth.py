"""Credential for the browser extension: a scoped token (`skx_...`) that only works on /extension routes.
The token is random, shown once, and stored as SHA-256 only. JWT routes never accept it (it is not a JWT) and the
extension routes never accept a JWT (it is not a known token hash). Logs never carry the token.
"""
from __future__ import annotations
import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.models import ExtensionToken, User
TOKEN_PREFIX = "skx_"
TOKEN_TTL = timedelta(days=30)
LAST_USED_INTERVAL = timedelta(minutes=1)
_bearer = HTTPBearer(auto_error=False)
def utcnow() -> datetime:
    """Single clock for pairing and tokens, so tests can freeze it."""
    return datetime.now(UTC)
def sha256_hex(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()
def new_token() -> str:
    return TOKEN_PREFIX + secrets.token_urlsafe(32)
class ExtensionAuth:
    """The authenticated user and the token row (for `me`)."""
    def __init__(self, user: User, token: ExtensionToken) -> None:
        self.user = user
        self.token = token
def _unauthorized() -> HTTPException:
    return HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated", headers={"WWW-Authenticate": "Bearer"})
def require_extension_auth(credentials: HTTPAuthorizationCredentials | None = Depends(_bearer), db: Session = Depends(get_db)) -> ExtensionAuth:
    if credentials is None or not credentials.credentials.startswith(TOKEN_PREFIX):
        raise _unauthorized()
    now = utcnow()
    row = (
        db.query(ExtensionToken)
        .filter(ExtensionToken.token_hash == sha256_hex(credentials.credentials), ExtensionToken.revoked_at.is_(None), ExtensionToken.expires_at > now)
        .first()
    )
    if row is None:
        raise _unauthorized()
    user = db.get(User, row.user_id)
    if user is None or user.role != "job_seeker":
        raise _unauthorized()
    if row.last_used_at is None or now - row.last_used_at >= LAST_USED_INTERVAL:
        row.last_used_at = now
        db.commit()
    return ExtensionAuth(user, row)
def require_extension_token(auth: ExtensionAuth = Depends(require_extension_auth)) -> User:
    return auth.user
