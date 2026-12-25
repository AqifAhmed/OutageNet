import logging

from fastapi import APIRouter, Response
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api.deps import Db, RedisClient

log = logging.getLogger("outagenet.api")
router = APIRouter(tags=["System"])


@router.get("/health")
def health(db: Db, redis: RedisClient, response: Response) -> dict:
    status = {"api": "ok", "database": "ok", "redis": "ok"}
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError:
        log.exception("health check: database")
        status["database"] = "unavailable"
    try:
        redis.ping()
    except RedisError:
        log.exception("health check: redis")
        status["redis"] = "unavailable"
    if "unavailable" in status.values():
        response.status_code = 503
    return status
