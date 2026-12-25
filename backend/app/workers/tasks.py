import smtplib

from app.workers import email
from app.workers.celery_app import celery


@celery.task(
    name="sendAccountEmails",
    autoretry_for=(OSError, smtplib.SMTPException),
    retry_backoff=10,
    max_retries=5,
    argsrepr="(hidden)",
)
def send_account_email(kind: str, to: str, name: str, token: str) -> None:
    email.send_email(email.build_account_email(kind, to, name, token))
