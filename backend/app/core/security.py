"""Password hashing and JWT issue/verify."""

from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError, VerifyMismatchError

from app.config import settings

_hasher = PasswordHasher()

TokenType = Literal["access", "refresh"]


class AuthError(Exception):
    """Credentials or token were not acceptable."""


# --------------------------------------------------------------------------- #
# Passwords
# --------------------------------------------------------------------------- #


def hash_password(plain: str) -> str:
    return _hasher.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return _hasher.verify(hashed, plain)
    except (VerifyMismatchError, VerificationError, ValueError):
        return False


def needs_rehash(hashed: str) -> bool:
    try:
        return _hasher.check_needs_rehash(hashed)
    except Exception:
        return False


# --------------------------------------------------------------------------- #
# Tokens
# --------------------------------------------------------------------------- #


def _encode(
    subject: str, token_type: TokenType, lifetime: timedelta, **claims: Any
) -> str:
    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "sub": subject,
        "type": token_type,
        "iat": int(now.timestamp()),
        "exp": int((now + lifetime).timestamp()),
        "jti": uuid.uuid4().hex,
        **claims,
    }
    return jwt.encode(payload, settings.secret_key, algorithm=settings.algorithm)


def create_access_token(user_id: uuid.UUID | str, role: str) -> str:
    return _encode(
        str(user_id), "access",
        timedelta(minutes=settings.access_token_minutes),
        role=role,
    )


def create_refresh_token(user_id: uuid.UUID | str) -> str:
    return _encode(
        str(user_id), "refresh", timedelta(days=settings.refresh_token_days)
    )


def decode_token(token: str, expect: TokenType) -> dict[str, Any]:
    """Decode and verify a token, including that it is of the expected type.

    Checking ``type`` matters: without it a refresh token would be accepted as a
    bearer credential, which would silently extend session lifetime to the
    refresh window.
    """
    try:
        payload = jwt.decode(
            token, settings.secret_key, algorithms=[settings.algorithm]
        )
    except jwt.ExpiredSignatureError as exc:
        raise AuthError("Token has expired") from exc
    except jwt.InvalidTokenError as exc:
        raise AuthError("Token is not valid") from exc

    if payload.get("type") != expect:
        raise AuthError(f"Expected a {expect} token")
    if not payload.get("sub"):
        raise AuthError("Token has no subject")
    return payload


def token_fingerprint(token: str) -> str:
    """SHA-256 of a refresh token, so the database never stores the token."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def random_token(length: int = 32) -> str:
    return secrets.token_urlsafe(length)
