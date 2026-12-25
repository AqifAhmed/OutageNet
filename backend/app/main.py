"""The OutageNet REST API."""

import logging
import time
import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.api.errors import add_error_handlers
from app.api.routes import auth, register, reports, system
from app.core.config import get_settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("outagenet.requests")

app = FastAPI(title="OutageNet API", version="0.1.0")
add_error_handlers(app)


@app.middleware("http")
async def request_log(request: Request, call_next):
    """Gives every request an ID and logs how long it took."""
    request_id, start = uuid.uuid4().hex[:12], time.perf_counter()
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    log.info(
        "%s %s %s %s %.1f ms",
        request_id,
        request.method,
        request.url.path,
        response.status_code,
        (time.perf_counter() - start) * 1000,
    )
    return response


app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origins,
    allow_methods=["*"],
    allow_headers=["Authorization", "Content-Type"],
    allow_credentials=True,
)

for module in (auth, register, reports, system):
    app.include_router(module.router, prefix="/api/v1")
