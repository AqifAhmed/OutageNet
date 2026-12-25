"""Community events, facility booking and committee elections."""

from sqlalchemy import CheckConstraint, ForeignKey, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, created, one_of, pk, timestamp


class CommunityEvent(Base):
    __tablename__ = "community_events"
    __table_args__ = (CheckConstraint("capacity > 0", name="capacity"),)

    id: Mapped[pk]
    title: Mapped[str] = mapped_column(String(150))
    description: Mapped[str | None] = mapped_column(Text)
    starts_at: Mapped[timestamp]
    location: Mapped[str | None] = mapped_column(String(150))
    capacity: Mapped[int | None]


class Rsvp(Base):
    __tablename__ = "rsvps"
    __table_args__ = (UniqueConstraint("community_event_id", "user_id"),)

    id: Mapped[pk]
    community_event_id: Mapped[int] = mapped_column(ForeignKey("community_events.id"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[created]


class FacilitySlot(Base):
    __tablename__ = "facility_slots"
    __table_args__ = (
        CheckConstraint("ends_at > starts_at", name="ends_after_start"),
        CheckConstraint("capacity > 0", name="capacity"),
    )

    id: Mapped[pk]
    facility_name: Mapped[str] = mapped_column(String(100))
    starts_at: Mapped[timestamp]
    ends_at: Mapped[timestamp]
    capacity: Mapped[int] = mapped_column(server_default=text("1"))


class Booking(Base):
    __tablename__ = "bookings"
    __table_args__ = (UniqueConstraint("slot_id", "user_id"),)

    id: Mapped[pk]
    slot_id: Mapped[int] = mapped_column(ForeignKey("facility_slots.id"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[created]


class Election(Base):
    __tablename__ = "elections"
    __table_args__ = (
        CheckConstraint("closes_at > opens_at", name="closes_after_open"),
        CheckConstraint(one_of("status", "scheduled", "open", "closed"), name="status"),
    )

    id: Mapped[pk]
    title: Mapped[str] = mapped_column(String(150))
    opens_at: Mapped[timestamp]
    closes_at: Mapped[timestamp]
    status: Mapped[str] = mapped_column(String(10), server_default="scheduled")


class Position(Base):
    __tablename__ = "positions"

    id: Mapped[pk]
    election_id: Mapped[int] = mapped_column(ForeignKey("elections.id"))
    title: Mapped[str] = mapped_column(String(100))


class Candidate(Base):
    __tablename__ = "candidates"

    id: Mapped[pk]
    position_id: Mapped[int] = mapped_column(ForeignKey("positions.id"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))


class Vote(Base):
    __tablename__ = "votes"
    __table_args__ = (UniqueConstraint("position_id", "household_id"),)

    id: Mapped[pk]
    position_id: Mapped[int] = mapped_column(ForeignKey("positions.id"))
    candidate_id: Mapped[int] = mapped_column(ForeignKey("candidates.id"))
    household_id: Mapped[int] = mapped_column(ForeignKey("households.id"))
    cast_at: Mapped[created]
