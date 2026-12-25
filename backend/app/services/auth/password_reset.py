"""Password reset by a single-use link in an email."""

from redis import Redis
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import BadRequest
from app.core.security import hash_password, hash_token, new_token
from app.models import User
from app.services.auth.sessions import end_all_sessions, is_enabled


def _key(token: str) -> str:
    return f"password-reset:{hash_token(token)}"


def request_reset(db: Session, redis: Redis, email: str) -> tuple[User, str] | None:
    """Returns the user and the token to send, or None when the address has no account."""
    user = db.scalar(select(User).where(User.email == email.lower()))
    if user is None or not is_enabled(user):
        return None
    token = new_token()
    redis.set(_key(token), user.id, ex=get_settings().password_reset_minutes * 60)
    return user, token


def confirm_reset(db: Session, redis: Redis, token: str, new_password: str) -> None:
    user_id = redis.getdel(_key(token))  # read and deleted in one step, so the link works once
    user = db.get(User, int(user_id)) if user_id else None
    if user is None or not is_enabled(user):
        raise BadRequest("The link is invalid, used or expired", "invalid_reset_link")
    user.password_hash = hash_password(new_password)
    db.flush()
    end_all_sessions(redis, user.id)
