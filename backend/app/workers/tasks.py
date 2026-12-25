import logging
import smtplib

from kombu.exceptions import OperationalError
from sqlalchemy.exc import OperationalError as DatabaseError
from sqlalchemy.orm import Session

from app.core.redis import get_redis
from app.db.session import get_engine
from app.services.detection import engine
from app.services.detection.config import load_config
from app.workers import email
from app.workers.celery_app import celery

log = logging.getLogger("outagenet.workers")


@celery.task(
    name="sendAccountEmails",
    autoretry_for=(OSError, smtplib.SMTPException),
    retry_backoff=10,
    max_retries=5,
    argsrepr="(hidden)",
)
def send_account_email(kind: str, to: str, name: str, token: str) -> None:
    email.send_email(email.build_account_email(kind, to, name, token))


@celery.task(name="runDetection", autoretry_for=(DatabaseError,), retry_backoff=2, max_retries=3)
def run_detection(block_id: int | None = None) -> None:
    """Runs the detection engine for one block or, when Celery Beat starts it, for every block with pending reports."""
    config = load_config(get_redis())
    with Session(get_engine()) as db:
        blocks = [block_id] if block_id is not None else engine.blocks_with_pending_reports(db)
        for block in blocks:
            engine.run_detection(db, block, config)
            db.commit()
        engine.merge_colony_outages(db, config)
        db.commit()


def queue_detection(block_id: int) -> None:
    """Queues a detection job. The report is already saved, so a queue that is down must not fail the request."""
    try:
        run_detection.apply_async((block_id,), retry=False)
    except OperationalError:
        log.exception("detection job for block %s was not queued", block_id)
