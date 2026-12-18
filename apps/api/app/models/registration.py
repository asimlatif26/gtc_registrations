"""`registration` (one per person per event) and `document` (student ID card images), docs/DATA_MODEL.md."""

import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDPkMixin


class RegistrationStatus(enum.StrEnum):
    draft = "draft"
    submitted = "submitted"
    waitlisted = "waitlisted"
    changes_requested = "changes_requested"
    approved = "approved"
    rejected = "rejected"
    revoked = "revoked"
    withdrawn = "withdrawn"


class ApprovalRoute(enum.StrEnum):
    focal = "focal"
    admin = "admin"


class RegistrationSource(enum.StrEnum):
    online = "online"
    onsite = "onsite"
    admin = "admin"


# Statuses that still hold an enrollment number (a withdrawn/rejected student frees it).
_LIVE = "status NOT IN ('withdrawn', 'rejected')"


class Registration(UUIDPkMixin, TimestampMixin, Base):
    __tablename__ = "registration"
    event_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("event.id"))
    person_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("person.id"))
    category_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("category.id"))
    event_institute_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("event_institute.id"), index=True
    )
    enrollment_no: Mapped[str | None] = mapped_column(String(40))
    student_card_doc_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("document.id", use_alter=True, name="fk_registration_student_card_doc")
    )
    department: Mapped[str | None] = mapped_column(String(120))
    designation: Mapped[str | None] = mapped_column(String(120))
    extra: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")  # programme, semester
    days: Mapped[int] = mapped_column(SmallInteger, default=7, server_default="7")  # bitmask, bit 0 = 19 Jan
    photo_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("photo.id"))
    status: Mapped[RegistrationStatus] = mapped_column(
        Enum(RegistrationStatus, name="registration_status"), default=RegistrationStatus.draft
    )
    approval_route: Mapped[ApprovalRoute | None] = mapped_column(Enum(ApprovalRoute, name="approval_route"))
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    waitlisted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # waitlist order
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("staff_user.id"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    review_note: Mapped[str | None] = mapped_column(Text)
    attendee_code: Mapped[str | None] = mapped_column(String(20), unique=True)
    card_version: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    institutional_email_verified: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    handed_over_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    handed_over_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("staff_user.id"))
    handed_over_method: Mapped[str | None] = mapped_column(String(12))
    # Focal person asks the organizers to re-issue (wrong details on a printed card).
    reissue_requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reissue_request_reason: Mapped[str | None] = mapped_column(Text)
    source: Mapped[RegistrationSource] = mapped_column(
        Enum(RegistrationSource, name="registration_source"), default=RegistrationSource.online
    )

    __table_args__ = (
        UniqueConstraint("event_id", "person_id", name="uq_registration_event_person"),
        # Enrollment number unique within an institute for an event (INSTITUTES_AND_FOCAL_PERSONS.md §4.5).
        Index(
            "uq_registration_enrollment",
            "event_institute_id",
            text("upper(enrollment_no)"),
            unique=True,
            postgresql_where=text(f"enrollment_no IS NOT NULL AND {_LIVE}"),
        ),
        Index("ix_registration_ei_status", "event_institute_id", "status"),
    )


class Document(UUIDPkMixin, TimestampMixin, Base):
    """Student ID card image: re-encoded, then AES-GCM encrypted in the private bucket (rule 1)."""

    __tablename__ = "document"
    registration_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("registration.id"), index=True)
    kind: Mapped[str] = mapped_column(String(20))  # student_card
    object_key: Mapped[str] = mapped_column(String)
    sha256: Mapped[str] = mapped_column(String(64))  # of the re-encoded plaintext
    mime: Mapped[str] = mapped_column(String(40))
    size_bytes: Mapped[int] = mapped_column(Integer)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
