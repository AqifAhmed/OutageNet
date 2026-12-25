"""Colony register, accounts and resident profiles."""

from sqlalchemy import CHAR, CheckConstraint, ForeignKey, String, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, created, one_of, pk, timestamp

ROLES = ("owner", "resident", "guard", "staff")


class Block(Base):
    __tablename__ = "blocks"

    id: Mapped[pk]
    name: Mapped[str] = mapped_column(String(50), unique=True)
    fcm_topic: Mapped[str] = mapped_column(String(100), unique=True)


class Household(Base):
    __tablename__ = "households"

    id: Mapped[pk]
    house_number: Mapped[str] = mapped_column(String(20), unique=True)
    block_id: Mapped[int] = mapped_column(ForeignKey("blocks.id"))
    category_id: Mapped[int] = mapped_column(ForeignKey("house_categories.id"))
    owner_name: Mapped[str] = mapped_column(String(100))
    owner_email: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(server_default=text("true"))

    block: Mapped[Block] = relationship()


class Invitation(Base):
    __tablename__ = "invitations"

    id: Mapped[pk]
    household_id: Mapped[int] = mapped_column(ForeignKey("households.id"))
    email: Mapped[str] = mapped_column(String(255))
    token_hash: Mapped[str] = mapped_column(CHAR(64), unique=True)
    expires_at: Mapped[timestamp]
    used_at: Mapped[timestamp | None]


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(one_of("role", *ROLES), name="role"),
        CheckConstraint("role IN ('staff', 'guard') OR household_id IS NOT NULL", name="household_required"),
    )

    id: Mapped[pk]
    household_id: Mapped[int | None] = mapped_column(ForeignKey("households.id"))
    full_name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(255), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(10))
    emergency_contact: Mapped[str | None] = mapped_column(String(150))
    fcm_token: Mapped[str | None] = mapped_column(String(255))

    household: Mapped[Household | None] = relationship()

    @property
    def block(self) -> Block | None:
        return self.household.block if self.household else None


class Vehicle(Base):
    __tablename__ = "vehicles"

    id: Mapped[pk]
    household_id: Mapped[int] = mapped_column(ForeignKey("households.id"))
    plate_number: Mapped[str] = mapped_column(String(20), unique=True)
    description: Mapped[str | None] = mapped_column(String(100))


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[pk]
    household_id: Mapped[int] = mapped_column(ForeignKey("households.id"))
    title: Mapped[str] = mapped_column(String(150))
    file_path: Mapped[str] = mapped_column(String(255))
    uploaded_at: Mapped[created]
