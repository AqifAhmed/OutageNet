"""House categories, tax slabs, invoices and payments."""

from datetime import date
from decimal import Decimal

from sqlalchemy import CheckConstraint, ForeignKey, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, one_of, pk, timestamp

Money = Numeric(10, 2)


class HouseCategory(Base):
    __tablename__ = "house_categories"
    __table_args__ = (CheckConstraint("monthly_fee >= 0", name="monthly_fee"),)

    id: Mapped[pk]
    name: Mapped[str] = mapped_column(String(50), unique=True)
    monthly_fee: Mapped[Decimal] = mapped_column(Money)


class TaxSlab(Base):
    __tablename__ = "tax_slabs"
    __table_args__ = (
        CheckConstraint("lower_limit >= 0", name="lower_limit"),
        CheckConstraint("upper_limit > lower_limit", name="upper_limit"),
        CheckConstraint("rate_percent BETWEEN 0 AND 100", name="rate_percent"),
    )

    id: Mapped[pk]
    category_id: Mapped[int] = mapped_column(ForeignKey("house_categories.id"))
    lower_limit: Mapped[Decimal] = mapped_column(Money)
    upper_limit: Mapped[Decimal | None] = mapped_column(Money)
    rate_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2))


class Invoice(Base):
    __tablename__ = "invoices"
    __table_args__ = (
        UniqueConstraint("household_id", "period"),
        CheckConstraint("base_amount >= 0", name="base_amount"),
        CheckConstraint("tax_amount >= 0", name="tax_amount"),
        CheckConstraint("total_amount = base_amount + tax_amount", name="total_amount"),
        CheckConstraint(one_of("status", "unpaid", "paid", "overdue"), name="status"),
    )

    id: Mapped[pk]
    household_id: Mapped[int] = mapped_column(ForeignKey("households.id"))
    period: Mapped[date]
    base_amount: Mapped[Decimal] = mapped_column(Money)
    tax_amount: Mapped[Decimal] = mapped_column(Money)
    total_amount: Mapped[Decimal] = mapped_column(Money)
    status: Mapped[str] = mapped_column(String(10), server_default="unpaid")
    due_date: Mapped[date]


class Payment(Base):
    __tablename__ = "payments"
    __table_args__ = (
        CheckConstraint("amount > 0", name="amount"),
        CheckConstraint(one_of("status", "pending", "succeeded", "failed"), name="status"),
    )

    id: Mapped[pk]
    invoice_id: Mapped[int] = mapped_column(ForeignKey("invoices.id"))
    gateway_ref: Mapped[str] = mapped_column(String(100), unique=True)
    amount: Mapped[Decimal] = mapped_column(Money)
    status: Mapped[str] = mapped_column(String(10), server_default="pending")
    paid_at: Mapped[timestamp | None]
