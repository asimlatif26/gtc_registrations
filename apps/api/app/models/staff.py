import enum
import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Integer, LargeBinary, String
from sqlalchemy.dialects.postgresql import CITEXT, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDPkMixin


class StaffRole(enum.StrEnum):
    super_admin = "super_admin"
    admin = "admin"
    focal_person = "focal_person"
    desk = "desk"
    gate = "gate"
    viewer = "viewer"


class StaffUser(UUIDPkMixin, TimestampMixin, Base):
    __tablename__ = "staff_user"
    username: Mapped[str] = mapped_column(CITEXT, unique=True)
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(CITEXT)
    password_hash: Mapped[str | None] = mapped_column(String(200))  # argon2id; null until set via welcome link
    totp_secret_enc: Mapped[bytes | None] = mapped_column(LargeBinary)
    role: Mapped[StaffRole] = mapped_column(Enum(StaffRole, name="staff_role"))
    institute_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("institute.id"))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    valid_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    password_setup_token_hash: Mapped[str | None] = mapped_column(String(64))
    password_setup_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Brute-force lockout (services/auth.py): consecutive wrong passwords, and when the temporary lock ends.
    failed_logins: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class StaffSession(UUIDPkMixin, TimestampMixin, Base):
    """Opaque bearer tokens (only the SHA-256 is stored)."""

    __tablename__ = "staff_session"
    staff_user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("staff_user.id"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
