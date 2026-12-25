"""One class for each table of the SDS, Section 5."""

from app.models.base import Base
from app.models.billing import HouseCategory, Invoice, Payment, TaxSlab
from app.models.community import (
    Booking,
    Candidate,
    CommunityEvent,
    Election,
    FacilitySlot,
    Position,
    Rsvp,
    Vote,
)
from app.models.incidents import Announcement, Comment, Event, EventBlock, NotificationMute, Report
from app.models.residents import Block, Document, Household, Invitation, User, Vehicle

__all__ = [
    "Announcement",
    "Base",
    "Block",
    "Booking",
    "Candidate",
    "Comment",
    "CommunityEvent",
    "Document",
    "Election",
    "Event",
    "EventBlock",
    "FacilitySlot",
    "HouseCategory",
    "Household",
    "Invitation",
    "Invoice",
    "NotificationMute",
    "Payment",
    "Position",
    "Report",
    "Rsvp",
    "TaxSlab",
    "User",
    "Vehicle",
    "Vote",
]
