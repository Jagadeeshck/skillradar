from __future__ import annotations

import time

import jwt

TEST_JWT_SECRET = "test-secret-test-secret-test-secret-0123456789"
DEFAULT_USER_ID = "00000000-0000-4000-8000-000000000001"


def mint_token(
    sub: str,
    email: str | None = None,
    *,
    secret: str = TEST_JWT_SECRET,
    audience: str = "authenticated",
    expires_in: int = 3600,
    algorithm: str = "HS256",
) -> str:
    now = int(time.time())
    claims = {"sub": sub, "aud": audience, "iat": now, "exp": now + expires_in}
    if email:
        claims["email"] = email
    return jwt.encode(claims, secret, algorithm=algorithm)
