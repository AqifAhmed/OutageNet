"""Password hashing, random single-use tokens and signed JWTs."""

import hashlib
import secrets
import time
import uuid
from functools import lru_cache

import bcrypt
import jwt

from app.core.config import get_settings
from app.core.errors import Unauthorized

ALGORITHM = "HS256"
MAX_PASSWORD_BYTES = 72  # bcrypt reads no further than this


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, password_hash: str) -> bool:
    raw = password.encode()
    return len(raw) <= MAX_PASSWORD_BYTES and bcrypt.checkpw(raw, password_hash.encode())


@lru_cache
def dummy_hash() -> str:
    """Checked when the email is unknown, so that a login takes as long as with a real account."""
    return hash_password(secrets.token_urlsafe(16))


def new_token() -> str:
    """A random 32-byte token for a link in an email."""
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _encode(claims: dict, lifetime_seconds: int) -> str:
    now = time.time()
    return jwt.encode({**claims, "iat": now, "exp": int(now) + lifetime_seconds}, get_settings().jwt_secret, ALGORITHM)


def create_access_token(user_id: int, role: str, household_id: int | None, block_id: int | None) -> str:
    claims = {"sub": str(user_id), "type": "access", "role": role, "household_id": household_id, "block_id": block_id}
    return _encode(claims, get_settings().access_token_minutes * 60)


def create_refresh_token(user_id: int) -> str:
    claims = {"sub": str(user_id), "type": "refresh", "jti": uuid.uuid4().hex}
    return _encode(claims, get_settings().refresh_token_days * 86400)


def decode_token(token: str, expected_type: str) -> dict:
    try:
        claims = jwt.decode(
            token, get_settings().jwt_secret, algorithms=[ALGORITHM], options={"require": ["sub", "exp", "iat"]}
        )
    except jwt.InvalidTokenError as err:
        raise Unauthorized("The token is invalid or has expired", "invalid_token") from err
    if claims.get("type") != expected_type:
        raise Unauthorized("The token is invalid or has expired", "invalid_token")
    return claims
