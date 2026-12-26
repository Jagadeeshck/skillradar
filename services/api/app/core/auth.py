from __future__ import annotations

import uuid
from dataclasses import dataclass

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWKClient
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.models import User

_bearer = HTTPBearer(auto_error=False)
_ALLOWED_JWKS_ALGORITHMS = ["ES256", "RS256", "EdDSA"]
_jwks_clients: dict[str, PyJWKClient] = {}


@dataclass(frozen=True)
class AuthClaims:
    sub: str
    email: str | None = None


class AuthError(Exception):
    """Token is missing, malformed, expired or otherwise not acceptable. Never carries token data."""


def _jwks_client(url: str) -> PyJWKClient:
    client = _jwks_clients.get(url)
    if client is None:
        client = _jwks_clients[url] = PyJWKClient(url, cache_keys=True)
    return client


def decode_token(token: str) -> AuthClaims:
    secret = settings.supabase_jwt_secret
    jwks_url = settings.supabase_jwks_url
    if not secret and not jwks_url:
        raise AuthError("auth not configured")
    try:
        header = jwt.get_unverified_header(token)
        alg = str(header.get("alg", ""))
        if alg.lower() == "none":
            raise AuthError("unsupported algorithm")
        options = {"require": ["exp", "sub"]}
        kwargs: dict[str, object] = {"audience": settings.supabase_jwt_audience, "options": options}
        if settings.supabase_jwt_issuer:
            kwargs["issuer"] = settings.supabase_jwt_issuer
        if jwks_url:
            if alg not in _ALLOWED_JWKS_ALGORITHMS:
                raise AuthError("unsupported algorithm")
            key = _jwks_client(jwks_url).get_signing_key_from_jwt(token).key
            payload = jwt.decode(token, key, algorithms=[alg], **kwargs)
        else:
            if alg != "HS256":
                raise AuthError("unsupported algorithm")
            payload = jwt.decode(token, secret, algorithms=["HS256"], **kwargs)
    except AuthError:
        raise
    except Exception as exc:  # jwt.PyJWTError, JWKS fetch errors, malformed headers
        raise AuthError("invalid token") from exc
    try:
        sub = str(uuid.UUID(str(payload["sub"])))
    except ValueError as exc:
        raise AuthError("invalid subject") from exc
    email = payload.get("email")
    return AuthClaims(sub=sub, email=email if isinstance(email, str) else None)


def get_claims(credentials: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> AuthClaims:
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Not authenticated",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if credentials is None or not credentials.credentials:
        raise unauthorized
    try:
        return decode_token(credentials.credentials)
    except AuthError:
        raise unauthorized from None


def get_current_user(claims: AuthClaims = Depends(get_claims), db: Session = Depends(get_db)) -> User:
    user = db.get(User, claims.sub)
    if user is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="registration_required")
    return user


def require_user(user: User = Depends(get_current_user)) -> User:
    return user


def require_role(*roles: str):  # type: ignore[no-untyped-def]
    def dependency(user: User = Depends(require_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="insufficient_role")
        return user

    return dependency
