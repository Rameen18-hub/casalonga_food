"""
Password hashing and session tokens for per-user authentication.

Audit finding addressed: "Single shared API key today, not per-user
accounts." Replaces the single shared X-API-Key model with real user
accounts (username + password) and issued session tokens.

Uses only the Python standard library (hashlib, hmac, secrets) — no new
dependency (no passlib/PyJWT) was added, since previous Docker builds on
this project were already slow/unreliable and a new dependency was judged
not worth the added build risk for what stdlib can already do safely.
"""
import base64
import hashlib
import hmac
import json
import time
from typing import Optional

from app.config import settings

PBKDF2_ITERATIONS = 260_000
TOKEN_TTL_SECONDS = 60 * 60 * 12  # 12 hours


def hash_password(password: str, salt: Optional[bytes] = None) -> tuple[str, str]:
    """Returns (hash_hex, salt_hex)."""
    if salt is None:
        import secrets as _secrets
        salt = _secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PBKDF2_ITERATIONS)
    return digest.hex(), salt.hex()


def verify_password(password: str, hash_hex: str, salt_hex: str) -> bool:
    salt = bytes.fromhex(salt_hex)
    candidate, _ = hash_password(password, salt)
    return hmac.compare_digest(candidate, hash_hex)


def _signing_key() -> bytes:
    # Falls back to API_KEY as a signing secret if a dedicated one isn't
    # set, so this works with the existing .env without requiring a new
    # variable — but a dedicated SESSION_SECRET is recommended in production.
    secret = settings.SESSION_SECRET or settings.API_KEY or "insecure-dev-secret"
    return secret.encode()


def create_token(username: str, role: str) -> str:
    payload = {"sub": username, "role": role, "exp": int(time.time()) + TOKEN_TTL_SECONDS}
    payload_bytes = json.dumps(payload).encode()
    payload_b64 = base64.urlsafe_b64encode(payload_bytes).rstrip(b"=")
    signature = hmac.new(_signing_key(), payload_b64, hashlib.sha256).digest()
    sig_b64 = base64.urlsafe_b64encode(signature).rstrip(b"=")
    return f"{payload_b64.decode()}.{sig_b64.decode()}"


def decode_token(token: str) -> Optional[dict]:
    try:
        payload_b64, sig_b64 = token.split(".")
        expected_sig = hmac.new(_signing_key(), payload_b64.encode(), hashlib.sha256).digest()
        expected_sig_b64 = base64.urlsafe_b64encode(expected_sig).rstrip(b"=").decode()
        if not hmac.compare_digest(sig_b64, expected_sig_b64):
            return None
        padded = payload_b64 + "=" * (-len(payload_b64) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded))
        if payload.get("exp", 0) < time.time():
            return None
        return payload
    except Exception:
        return None
