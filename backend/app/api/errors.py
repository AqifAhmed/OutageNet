"""One JSON error format for the whole API: a code and a readable message."""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError
from starlette.exceptions import HTTPException

from app.core.errors import ServiceError

log = logging.getLogger("outagenet.api")


def _body(status: int, code: str, message: str, headers: dict | None = None, **extra) -> JSONResponse:
    return JSONResponse({"code": code, "message": message, **extra}, status, headers=headers)


def add_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ServiceError)
    def service_error(_: Request, err: ServiceError):
        headers = {"WWW-Authenticate": "Bearer"} if err.status == 401 else None
        return _body(err.status, err.code, err.message, headers)

    @app.exception_handler(RequestValidationError)
    def invalid_input(_: Request, err: RequestValidationError):
        # the rejected value is left out, because it may be a password or a token
        errors = [{"field": ".".join(str(p) for p in e["loc"][1:]), "reason": e["msg"]} for e in err.errors()]
        return _body(422, "invalid_input", "Some fields are missing or invalid", errors=errors)

    @app.exception_handler(IntegrityError)
    def conflict(_: Request, err: IntegrityError):
        log.warning("constraint violated: %s", getattr(err.orig.diag, "constraint_name", None))
        return _body(409, "conflict", "The change conflicts with existing data")

    @app.exception_handler(HTTPException)
    def http_error(_: Request, err: HTTPException):
        return _body(err.status_code, "http_error", str(err.detail), err.headers)

    @app.exception_handler(Exception)
    def unexpected(_: Request, err: Exception):
        # the server logs the traceback; the client only learns that it failed
        return _body(500, "server_error", "Something went wrong on the server")
