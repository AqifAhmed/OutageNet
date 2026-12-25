import logging
import smtplib

from kombu.exceptions import OperationalError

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


@celery.task(name="runDetection")
def run_detection(block_id: int) -> None:
    """Runs the detection engine for a block. The engine is added in US-04; until then reports stay pending."""
    log.info("detection requested for block %s", block_id)


def queue_detection(block_id: int) -> None:
    """Queues a detection job. The report is already saved, so a queue that is down must not fail the request."""
    try:
        run_detection.apply_async((block_id,), retry=False)
    except OperationalError:
        log.exception("detection job for block %s was not queued", block_id)
