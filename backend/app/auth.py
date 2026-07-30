"""
Authentication for the invoice API.

Primary path: per-user login (see routers/auth.py) issuing a Bearer
session token, validated here on every request. This replaced the
original single-shared-key model.

Legacy path: X-API-Key is still accepted if API_KEY is configured, purely
for backwards compatibility with scripts/service-to-service calls that
predate per-user login — it does not identify *which* user made the call,
only that the caller holds the shared secret. New integrations should use
a real user login instead.
"""
from fastapi import Header, HTTPException, status

from app.config import settings
from app.security import decode_token


async def require_auth(
    authorization: str = Header(default=""),
    x_api_key: str = Header(default=""),
) -> dict:
    """Returns a dict like {"sub": username, "role": role} on success."""
    if authorization.startswith("Bearer "):
        token = authorization[len("Bearer "):]
        payload = decode_token(token)
        if payload:
            return payload
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session token. Please log in again.",
        )

    # Legacy shared-key fallback.
    if settings.API_KEY and x_api_key == settings.API_KEY:
        return {"sub": "service-key", "role": "admin"}

    # If neither auth mechanism is configured at all (e.g. bare-bones local
    # dev with no API_KEY and no users yet), auth is skipped — but this is
    # never the case once at least one user account exists, and is not a
    # safe default outside localhost-only use.
    if not settings.API_KEY and not settings.SESSION_SECRET:
        return {"sub": "anonymous-dev", "role": "admin"}

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication required. Log in via /api/auth/login and send "
               "'Authorization: Bearer <token>', or use X-API-Key.",
    )


# Kept as an alias so any code/tests still referencing the old name keep working.
require_api_key = require_auth
