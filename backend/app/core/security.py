"""Security utilities: password hashing and JWT creation/verification.

Kept as pure functions so they are easy to unit-test without a running server.

Refresh token storage strategy
--------------------------------
We store sha256(refresh_token) in Redis, not the raw token.  If Redis is ever
compromised an attacker gets hashes, not live tokens.  On /refresh we verify
by hashing the incoming token and comparing to the stored hash.
"""

import hashlib
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from jose import jwt
from passlib.context import CryptContext

from app.config import settings

# bcrypt is intentionally slow (cost factor ~12) to resist brute-force.
_pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


# ── Passwords ─────────────────────────────────────────────────────────────────


def hash_password(plain: str) -> str:
    return str(_pwd_context.hash(plain))


def verify_password(plain: str, hashed: str) -> bool:
    return bool(_pwd_context.verify(plain, hashed))


# ── JWT ───────────────────────────────────────────────────────────────────────


def _make_token(payload: dict[str, object], expires_delta: timedelta) -> str:
    """Sign a JWT with an absolute expiry and a unique jti claim.

    jti (JWT ID) is a random UUID added to every token so that two tokens
    issued for the same user within the same second are never byte-for-byte
    identical (important for refresh token rotation tests and replay detection).
    """
    expire = datetime.now(tz=timezone.utc) + expires_delta
    to_encode = {**payload, "exp": expire, "jti": str(uuid.uuid4())}
    return str(jwt.encode(to_encode, settings.jwt_secret_key, algorithm=settings.jwt_algorithm))


def create_access_token(user_id: str) -> str:
    return _make_token(
        {"sub": user_id, "type": "access"},
        timedelta(minutes=settings.access_token_expire_minutes),
    )


def create_refresh_token(user_id: str) -> str:
    return _make_token(
        {"sub": user_id, "type": "refresh"},
        timedelta(days=settings.refresh_token_expire_days),
    )


def decode_token(token: str) -> dict[str, Any]:
    """Decode and verify a JWT.  Raises JWTError on any failure."""
    return jwt.decode(  # type: ignore[no-any-return]
        token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm]
    )


# ── Refresh token hashing ─────────────────────────────────────────────────────


def hash_refresh_token(token: str) -> str:
    """SHA-256 hex digest — stored in Redis instead of the raw token."""
    return hashlib.sha256(token.encode()).hexdigest()


def refresh_token_redis_key(user_id: str) -> str:
    return f"user:{user_id}:refresh"
