"""`event` and `category` (docs/DATA_MODEL.md › Reference)."""

from datetime import date, datetime

from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, SmallInteger, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDPkMixin


class Event(UUIDPkMixin, TimestampMixin, Base):
    __tablename__ = "event"
    __table_args__ = (CheckConstraint("handover_gate_check in ('note', 'amber')", name="handover_gate_check"),)

    code: Mapped[str] = mapped_column(String(12), unique=True)  # GTC27
    name: Mapped[str] = mapped_column(Text)
    venue: Mapped[str] = mapped_column(Text)
    starts_on: Mapped[date] = mapped_column(Date)
    ends_on: Mapped[date] = mapped_column(Date)
    institute_applications_open_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    registration_opens_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    registration_closes_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    focal_approval_closes_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    onsite_registration: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    signing_kid: Mapped[str] = mapped_column(String(16))  # gtc27a
    handover_gate_check: Mapped[str] = mapped_column(String(8), default="note", server_default="note")
    is_active: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")


class Category(UUIDPkMixin, TimestampMixin, Base):
    __tablename__ = "category"

    code: Mapped[str] = mapped_column(String(4), unique=True)  # FP, ST only (DECISIONS P2/P3)
    name: Mapped[str] = mapped_column(Text)
    uses_seat: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    requires_student_card: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    default_days: Mapped[int] = mapped_column(SmallInteger, default=7, server_default="7")
