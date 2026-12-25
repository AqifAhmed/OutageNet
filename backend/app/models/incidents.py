"""Reports, events, the comment thread and announcements."""

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, created, one_of, pk, timestamp

UTILITIES = ("electricity", "water", "gas")
ANNOUNCEMENT_CATEGORIES = ("general", "billing", "events", "elections", "maintenance")


class Report(Base):
    __tablename__ = "reports"
    __table_args__ = (
        CheckConstraint(one_of("kind", "outage", "security"), name="kind"),
        CheckConstraint(one_of("utility_type", *UTILITIES), name="utility_type"),
        CheckConstraint(one_of("status", "pending", "grouped", "duplicate", "rejected"), name="status"),
        CheckConstraint("kind <> 'outage' OR utility_type IS NOT NULL", name="outage_utility"),
        CheckConstraint("kind = 'security' OR household_id IS NOT NULL", name="outage_household"),
        Index(None, "block_id", "created_at"),
    )

    id: Mapped[pk]
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    block_id: Mapped[int] = mapped_column(ForeignKey("blocks.id"))
    household_id: Mapped[int | None] = mapped_column(ForeignKey("households.id"))
    event_id: Mapped[int | None] = mapped_column(ForeignKey("events.id"))
    kind: Mapped[str] = mapped_column(String(10))
    utility_type: Mapped[str | None] = mapped_column(String(12))
    is_active_threat: Mapped[bool] = mapped_column(server_default=text("false"))
    description: Mapped[str | None] = mapped_column(String(200))
    location: Mapped[str | None] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(10), server_default="pending")
    created_at: Mapped[created]


class Event(Base):
    __tablename__ = "events"
    __table_args__ = (
        CheckConstraint(one_of("type", "outage", "security", "weather"), name="type"),
        CheckConstraint(one_of("utility_type", *UTILITIES), name="utility_type"),
        CheckConstraint(one_of("scope", "household", "block", "colony"), name="scope"),
        CheckConstraint(one_of("status", "active", "resolved"), name="status"),
        CheckConstraint("ended_at > started_at", name="ended_after_start"),
        Index(None, "status", "started_at"),
    )

    id: Mapped[pk]
    type: Mapped[str] = mapped_column(String(10))
    utility_type: Mapped[str | None] = mapped_column(String(12))
    scope: Mapped[str] = mapped_column(String(10))
    status: Mapped[str] = mapped_column(String(10), server_default="active")
    cause: Mapped[str | None] = mapped_column(String(255))
    started_at: Mapped[timestamp]
    ended_at: Mapped[timestamp | None]
    est_restoration_at: Mapped[timestamp | None]


class EventBlock(Base):
    __tablename__ = "event_blocks"

    event_id: Mapped[int] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"), primary_key=True)
    block_id: Mapped[int] = mapped_column(ForeignKey("blocks.id"), primary_key=True)


class Comment(Base):
    __tablename__ = "comments"

    id: Mapped[pk]
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    body: Mapped[str] = mapped_column(Text)
    is_official: Mapped[bool] = mapped_column(server_default=text("false"))
    created_at: Mapped[created]


class Announcement(Base):
    __tablename__ = "announcements"
    __table_args__ = (CheckConstraint(one_of("category", *ANNOUNCEMENT_CATEGORIES), name="category"),)

    id: Mapped[pk]
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    category: Mapped[str] = mapped_column(String(20))
    title: Mapped[str] = mapped_column(String(150))
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[created]


class NotificationMute(Base):
    __tablename__ = "notification_mutes"
    __table_args__ = (CheckConstraint(one_of("category", *ANNOUNCEMENT_CATEGORIES), name="category"),)

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    category: Mapped[str] = mapped_column(String(20), primary_key=True)
