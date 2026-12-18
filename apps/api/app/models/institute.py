import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    ARRAY,
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPkMixin


class InstituteType(enum.StrEnum):
    university = "university"
    college = "college"
    research_institute = "research_institute"
    other = "other"


class InstituteStatus(enum.StrEnum):
    pending = "pending"
    active = "active"
    suspended = "suspended"


class EventInstituteStatus(enum.StrEnum):
    draft = "draft"  # GUESS: added so an application can be filled in over several calls before submit
    applied = "applied"
    changes_requested = "changes_requested"
    approved = "approved"
    rejected = "rejected"
    suspended = "suspended"


class InstituteCatalog(UUIDPkMixin, Base):
    """Pre-loaded names for the application picker (HEC list). Not an institute until someone applies."""

    __tablename__ = "institute_catalog"
    name: Mapped[str] = mapped_column(Text, unique=True)
    city: Mapped[str | None] = mapped_column(String(80))
    type: Mapped[InstituteType] = mapped_column(Enum(InstituteType, name="institute_type"))
    hec_recognised: Mapped[bool] = mapped_column(Boolean, default=True)


class Institute(UUIDPkMixin, TimestampMixin, Base):
    __tablename__ = "institute"
    name: Mapped[str] = mapped_column(Text, unique=True)
    short_name: Mapped[str] = mapped_column(String(12))
    short_code: Mapped[str] = mapped_column(String(6), unique=True)
    type: Mapped[InstituteType] = mapped_column(Enum(InstituteType, name="institute_type"))
    city: Mapped[str] = mapped_column(String(80))
    hec_recognised: Mapped[bool] = mapped_column(Boolean, default=False)
    lost_found_address: Mapped[str] = mapped_column(Text)
    lost_found_phone: Mapped[str] = mapped_column(String(20))
    logo_key: Mapped[str | None]
    logo_vector_key: Mapped[str | None]
    colour_hex: Mapped[str | None] = mapped_column(String(7))
    colour_suggestions: Mapped[dict | None] = mapped_column(JSONB)
    colour_confirmed_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("staff_user.id", use_alter=True, name="fk_institute_colour_confirmed_by")
    )
    colour_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    email_domains: Mapped[list[str]] = mapped_column(ARRAY(String(253)), default=list)
    # Off by default (DECISIONS Q1, 19 Dec): any email accepted; admin may still switch strict checking on.
    require_institutional_email: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    status: Mapped[InstituteStatus] = mapped_column(
        Enum(InstituteStatus, name="institute_status"), default=InstituteStatus.pending
    )

    __table_args__ = (CheckConstraint("short_code ~ '^[A-Z0-9]{2,6}$'", name="short_code"),)


class FocalPerson(UUIDPkMixin, TimestampMixin, Base):
    __tablename__ = "focal_person"
    person_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("person.id"))
    institute_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("institute.id"), index=True)
    designation: Mapped[str] = mapped_column(String(120))
    department: Mapped[str] = mapped_column(String(120))
    official_email: Mapped[str] = mapped_column(String(254))
    staff_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("staff_user.id"))
    active: Mapped[bool] = mapped_column(Boolean, default=False)  # true once admin approves
    replaced_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("focal_person.id"))

    __table_args__ = (
        # Rule 5: one ACTIVE focal person per institute.
        Index("uq_focal_person_one_active", "institute_id", unique=True, postgresql_where=text("active")),
    )


class EventInstitute(UUIDPkMixin, TimestampMixin, Base):
    __tablename__ = "event_institute"
    event_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("event.id"))
    institute_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("institute.id"))
    focal_person_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("focal_person.id"), unique=True)
    status: Mapped[EventInstituteStatus] = mapped_column(
        Enum(EventInstituteStatus, name="event_institute_status"), default=EventInstituteStatus.draft
    )
    seat_quota: Mapped[int] = mapped_column(Integer, default=50, server_default="50")
    seats_requested: Mapped[int | None] = mapped_column(Integer)
    seats_request_reason: Mapped[str | None] = mapped_column(Text)
    join_code: Mapped[str | None] = mapped_column(String(12), unique=True)
    join_code_rotated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    applicant_email: Mapped[str] = mapped_column(String(254))  # OTP-verified email that owns the application
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    approved_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("staff_user.id"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    review_note: Mapped[str | None] = mapped_column(Text)

    institute: Mapped[Institute] = relationship(lazy="joined")
    focal_person: Mapped[FocalPerson] = relationship(lazy="joined")

    __table_args__ = (
        UniqueConstraint("event_id", "institute_id", name="uq_event_institute_event_id"),
        CheckConstraint("seat_quota >= 0", name="seat_quota"),
    )


class SeatRequest(UUIDPkMixin, TimestampMixin, Base):
    __tablename__ = "seat_request"
    event_institute_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("event_institute.id"))
    requested_extra: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    granted: Mapped[int | None] = mapped_column(Integer)
    decided_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("staff_user.id"))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
