"""Unit tests for core/security.py.

These tests run without Mongo or Redis — pure function testing.
"""

import time

import pytest
from jose import JWTError

from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    hash_refresh_token,
    verify_password,
)

# ── Password hashing ──────────────────────────────────────────────────────────


def test_hash_password_produces_different_hashes_each_time() -> None:
    # bcrypt salts each hash, so two calls on the same input differ.
    h1 = hash_password("secret123")
    h2 = hash_password("secret123")
    assert h1 != h2


def test_verify_password_correct() -> None:
    hashed = hash_password("correct-horse-battery")
    assert verify_password("correct-horse-battery", hashed) is True


def test_verify_password_wrong() -> None:
    hashed = hash_password("correct-horse-battery")
    assert verify_password("wrong-password", hashed) is False


# ── JWT ───────────────────────────────────────────────────────────────────────


def test_access_token_roundtrip() -> None:
    token = create_access_token("user123")
    payload = decode_token(token)
    assert payload["sub"] == "user123"
    assert payload["type"] == "access"


def test_refresh_token_roundtrip() -> None:
    token = create_refresh_token("user456")
    payload = decode_token(token)
    assert payload["sub"] == "user456"
    assert payload["type"] == "refresh"


def test_decode_token_rejects_garbage() -> None:
    with pytest.raises(JWTError):
        decode_token("this.is.not.a.jwt")


def test_decode_token_rejects_tampered_signature() -> None:
    token = create_access_token("user789")
    # Change a full data character, avoiding unused base64 padding bits.
    prefix, signature = token.rsplit(".", 1)
    changed = "A" if signature[0] != "A" else "B"
    tampered = prefix + "." + changed + signature[1:]
    with pytest.raises(JWTError):
        decode_token(tampered)


def test_access_token_has_exp_in_future() -> None:
    token = create_access_token("u1")
    payload = decode_token(token)
    assert payload["exp"] > time.time()  # type: ignore[operator]


# ── Refresh token hashing ─────────────────────────────────────────────────────


def test_hash_refresh_token_is_deterministic() -> None:
    token = "some-refresh-token"
    assert hash_refresh_token(token) == hash_refresh_token(token)


def test_hash_refresh_token_different_input_gives_different_hash() -> None:
    assert hash_refresh_token("token-a") != hash_refresh_token("token-b")
