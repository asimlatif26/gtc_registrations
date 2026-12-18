import enum
import uuid

from sqlalchemy import Enum, Float, ForeignKey, Integer, LargeBinary, String
from sqlalchemy.dialects.postgresql import CITEXT, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDPkMixin


class IdType(enum.StrEnum):
    cnic = "cnic"
    bform = "bform"
    passport = "passport"


class Person(UUIDPkMixin, TimestampMixin, Base):
    """Reusable across events. ID number encrypted (AES-256-GCM) + keyed HMAC; never plaintext."""

    __tablename__ = "person"
    title: Mapped[str | None] = mapped_column(String(20))
    full_name: Mapped[str] = mapped_column(String(120))
    card_name: Mapped[str | None] = mapped_column(String(40))
    gender: Mapped[str | None] = mapped_column(String(10))
    nationality: Mapped[str | None] = mapped_column(String(60))
    id_type: Mapped[IdType] = mapped_column(Enum(IdType, name="id_type"))
    id_number_enc: Mapped[bytes] = mapped_column(LargeBinary)
    id_number_hmac: Mapped[str] = mapped_column(String(64), unique=True)
    id_last4: Mapped[str] = mapped_column(String(4))
    passport_country: Mapped[str | None] = mapped_column(String(2))
    email: Mapped[str] = mapped_column(CITEXT, unique=True)
    phone_e164: Mapped[str | None] = mapped_column(String(16))
    city: Mapped[str | None] = mapped_column(String(80))
    current_photo_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("photo.id", use_alter=True, name="fk_person_current_photo")
    )


class Photo(UUIDPkMixin, TimestampMixin, Base):
    __tablename__ = "photo"
    person_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("person.id"))
    original_key: Mapped[str | None]
    processed_key: Mapped[str | None]
    thumb_key: Mapped[str | None]
    face_count: Mapped[int | None] = mapped_column(Integer)
    blur_score: Mapped[float | None] = mapped_column(Float)
    brightness: Mapped[float | None] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    taken_via: Mapped[str | None] = mapped_column(String(20))
