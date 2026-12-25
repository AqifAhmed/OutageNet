"""Report intake: checks and saves a report. Grouping is left to the detection engine."""

from sqlalchemy.orm import Session

from app.core.errors import Forbidden
from app.models import Report, User


def record_outage(db: Session, user: User, utility_type: str) -> Report:
    """Saves an outage report with the household and block of the user."""
    if user.household is None:
        raise Forbidden("Only a member of a household can report an outage")
    report = Report(
        user_id=user.id,
        household_id=user.household_id,
        block_id=user.household.block_id,
        kind="outage",
        utility_type=utility_type,
    )
    db.add(report)
    db.flush()
    return report
