"""Authentication dependency and role guard."""

from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from redis import Redis
from sqlalchemy.orm import Session

from app.core.errors import Forbidden, Unauthorized
from app.core.redis import get_redis
from app.core.security import decode_token
from app.db.session import get_db
from app.models import User
from app.services.auth.sessions import load_user

Db = Annotated[Session, Depends(get_db)]
RedisClient = Annotated[Redis, Depends(get_redis)]
_bearer = HTTPBearer(auto_error=False)


def current_user(db: Db, credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)]) -> User:
    if credentials is None:
        raise Unauthorized("Log in to continue")
    claims = decode_token(credentials.credentials, "access")
    return load_user(db, int(claims["sub"]))


CurrentUser = Annotated[User, Depends(current_user)]


def require_role(*roles: str):
    def guard(user: CurrentUser) -> User:
        if user.role not in roles:
            raise Forbidden("Your role does not allow this action")
        return user

    return guard
