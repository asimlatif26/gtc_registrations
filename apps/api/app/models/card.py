"""`card` (one row per issued version) and `print_job` (docs/DATA_MODEL.md, CARD_DESIGN.md §7)."""

import uuid
from datetime import datetime

from sqlalchemy import ARRAY, DateTime, ForeignKey, Index, Integer, SmallInteger, String, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDPkMixin


class Card(UUIDPkMixin, TimestampMixin, Base):
    __tablename__ = "card"
    registration_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("registration.id"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    token_id: Mapped[str] = mapped_column(String(12), unique=True)
    token: Mapped[str] = mapped_column(Text)  # signed GTC1 token; no personal data (QR_SPEC.md)
    kid: Mapped[str] = mapped_column(String(16))
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # Institute colour, logo key, short name, address, phone + attendee fields used, frozen at issue time.
    theme_snapshot: Mapped[dict] = mapped_column(JSONB)
    front_png_key: Mapped[str | None] = mapped_column(String)
    back_png_key: Mapped[str | None] = mapped_column(String)
    superseded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    first_printed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    print_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")

    __table_args__ = (
        UniqueConstraint("registration_id", "version", name="uq_card_registration_version"),
        # At most one current (not superseded) card per registration.
        Index("uq_card_current", "registration_id", unique=True, postgresql_where=text("superseded_at IS NULL")),
    )


class PrintJob(UUIDPkMixin, TimestampMixin, Base):
    __tablename__ = "print_job"
    event_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("event.id"))
    event_institute_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("event_institute.id"), index=True
    )
    created_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("staff_user.id"))
    layout: Mapped[str] = mapped_column(
        String(20)
    )  # a4_9up_duplex | a4_9up_fronts | a4_9up_backs | alignment | cr80_single | png_zip
    selection: Mapped[str] = mapped_column(String(10))  # new | all | selected | reissued
    sort: Mapped[str] = mapped_column(String(12), default="name")
    gutter_mm: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")
    card_ids: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(UUID(as_uuid=True)), default=list)
    status: Mapped[str] = mapped_column(String(10), default="queued")  # queued | running | done | failed
    error: Mapped[str | None] = mapped_column(Text)
    file_key: Mapped[str | None] = mapped_column(String)
    file_name: Mapped[str | None] = mapped_column(String(120))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class EntrySlip(UUIDPkMixin, TimestampMixin, Base):
    """Pre-printed paper entry slip (DECISIONS P1, DESK_OPERATIONS.md §2): signed GTS1 QR, no person until bound."""

    __tablename__ = "entry_slip"
    event_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("event.id"))
    serial: Mapped[str] = mapped_column(String(8), unique=True)  # S-0142
    token_id: Mapped[str] = mapped_column(String(12), unique=True)
    token: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(8), default="blank")  # blank | bound | voided
    registration_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("registration.id"))
    valid_days: Mapped[int | None] = mapped_column(SmallInteger)
    reason: Mapped[str | None] = mapped_column(String(12))  # walk_in | lost_card | correction
    bound_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("staff_user.id"))
    bound_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    voided_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("staff_user.id"))
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    void_reason: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (
        # One bound slip per registration (DATA_MODEL.md).
        Index("uq_entry_slip_bound", "registration_id", unique=True, postgresql_where=text("status = 'bound'")),
    )


class GateEntry(UUIDPkMixin, TimestampMixin, Base):
    """One scan decision at the gate (DATA_MODEL.md `gate_entry`). `client_id` makes offline re-sync idempotent."""

    __tablename__ = "gate_entry"
    client_id: Mapped[str] = mapped_column(String(40), unique=True)
    registration_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("registration.id"), index=True
    )
    card_version: Mapped[int | None] = mapped_column(Integer)
    event_day: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # PKT midnight of the scan day
    device_id: Mapped[str | None] = mapped_column(String(64))
    staff_user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("staff_user.id"))
    scanned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    credential: Mapped[str] = mapped_column(String(8))  # card | slip
    slip_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("entry_slip.id"))
    # admitted | reentry | manual_override | denied_{revoked,day,superseded,slip,invalid}
    result: Mapped[str] = mapped_column(String(20))
    override_reason: Mapped[str | None] = mapped_column(Text)
    offline: Mapped[bool] = mapped_column(default=False)
