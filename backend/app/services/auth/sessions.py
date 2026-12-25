"""Token service: login, refresh and logout. Redis keeps the revocation list."""

import time
from dataclasses import dataclass

from redis import Redis
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import Unauthorized
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    dummy_hash,
    verify_password,
)
from app.models import User


@dataclass
class Tokens:
    access_token: str
    refresh_token: str


def _revoked_key(jti: str) -> str:
    return f"revoked:{jti}"


def _sessions_ended_key(user_id: int) -> str:
    return f"sessions-ended:{user_id}"


def is_enabled(user: User) -> bool:
    """An account stops working when the office deactivates its household."""
    return user.household is None or user.household.is_active


def load_user(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None or not is_enabled(user):
        raise Unauthorized("The account is not available", "account_unavailable")
    return user


def access_token_for(user: User) -> str:
    return create_access_token(
        user.id, user.role, user.household_id, user.household.block_id if user.household else None
    )


def start_session(user: User) -> Tokens:
    return Tokens(access_token_for(user), create_refresh_token(user.id))


def login(db: Session, email: str, password: str) -> User:
    user = db.scalar(select(User).where(User.email == email.lower()))
    correct = verify_password(password, user.password_hash if user else dummy_hash())
    if user is None or not correct or not is_enabled(user):
        raise Unauthorized("Wrong email or password", "wrong_credentials")
    return user


def refresh(db: Session, redis: Redis, refresh_token: str) -> str:
    claims = decode_token(refresh_token, "refresh")
    user_id = int(claims["sub"])
    ended = redis.get(_sessions_ended_key(user_id))
    if redis.exists(_revoked_key(claims["jti"])) or (ended and claims["iat"] <= float(ended)):
        raise Unauthorized("The token is invalid or has expired", "invalid_token")
    return access_token_for(load_user(db, user_id))


def logout(redis: Redis, refresh_token: str) -> None:
    claims = decode_token(refresh_token, "refresh")
    remaining = int(claims["exp"] - time.time())
    if remaining > 0:
        redis.set(_revoked_key(claims["jti"]), "1", ex=remaining)


def end_all_sessions(redis: Redis, user_id: int) -> None:
    """Refuses every refresh token issued until now."""
    redis.set(_sessions_ended_key(user_id), repr(time.time()), ex=get_settings().refresh_token_days * 86400)
