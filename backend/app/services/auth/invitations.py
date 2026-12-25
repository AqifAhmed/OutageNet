"""Invitation manager and account creator (US-01)."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import BadRequest, Conflict, NotFound
from app.core.security import hash_password, hash_token, new_token
from app.models import Household, Invitation, User


def create_invitation(db: Session, household_id: int) -> tuple[Invitation, str]:
    """Invites the registered owner. Returns the invitation and its token, which is never stored."""
    household = db.get(Household, household_id, with_for_update=True)
    if household is None:
        raise NotFound("Household not found")
    if not household.is_active:
        raise Conflict("The household is deactivated")
    if db.scalar(select(User.id).where(func.lower(User.email) == household.owner_email.lower())):
        raise Conflict("The registered owner already has an account")

    now = datetime.now(UTC)
    # a new invitation replaces any earlier one that is still open, so only the latest link works
    db.execute(
        update(Invitation)
        .where(
            Invitation.household_id == household.id,
            Invitation.email == household.owner_email,
            Invitation.used_at.is_(None),
            Invitation.expires_at > now,
        )
        .values(expires_at=now)
    )
    token = new_token()
    invitation = Invitation(
        household_id=household.id,
        email=household.owner_email,
        token_hash=hash_token(token),
        expires_at=now + timedelta(hours=get_settings().invitation_hours),
    )
    db.add(invitation)
    db.flush()
    return invitation, token


def redeem_invitation(db: Session, token: str, full_name: str, password: str) -> User:
    """Creates the account of an invited person. The locks make two redemptions at once impossible."""
    invitation = db.scalar(select(Invitation).where(Invitation.token_hash == hash_token(token)).with_for_update())
    if invitation is None or invitation.used_at is not None or invitation.expires_at <= datetime.now(UTC):
        raise BadRequest("The invitation is invalid, used or expired", "invalid_invitation")
    household = db.get(Household, invitation.household_id, with_for_update=True)
    if not household.is_active:
        raise BadRequest("The invitation is invalid, used or expired", "invalid_invitation")
    email = invitation.email.lower()
    if db.scalar(select(User.id).where(User.email == email)):
        raise Conflict("This email address already has an account")

    has_owner = db.scalar(select(User.id).where(User.household_id == household.id, User.role == "owner").limit(1))
    user = User(
        household_id=household.id,
        full_name=full_name,
        email=email,
        password_hash=hash_password(password),
        role="resident" if has_owner else "owner",
    )
    invitation.used_at = datetime.now(UTC)
    db.add(user)
    db.flush()
    return user
