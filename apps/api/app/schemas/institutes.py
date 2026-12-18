import re
import uuid
from datetime import datetime

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.models import EventInstituteStatus, IdType, InstituteType

DOMAIN_RE = re.compile(r"^(?=.{4,253}$)([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,}$")
HEX_RE = r"^#[0-9A-Fa-f]{6}$"


def clean_address(v: str) -> str:
    """Lost-and-found address printed on the card back: at most 3 lines of 60 characters."""
    lines = [ln.strip() for ln in v.strip().splitlines() if ln.strip()]
    if len(lines) > 3:
        raise ValueError("Use at most 3 lines.")
    if any(len(ln) > 60 for ln in lines):
        raise ValueError("Keep each line under 60 characters so it fits on the card.")
    return "\n".join(lines)


def clean_domains(v: list[str]) -> list[str]:
    out = []
    for d in v:
        d = d.strip().lower().lstrip("@")
        if not DOMAIN_RE.match(d):
            raise ValueError(f"'{d}' is not a valid email domain (e.g. stu.example.edu.pk).")
        if d not in out:
            out.append(d)
    return out


class OtpRequest(BaseModel):
    email: EmailStr


class OtpVerify(BaseModel):
    email: EmailStr
    code: str = Field(min_length=6, max_length=6)


class InstituteIn(BaseModel):
    catalog_id: uuid.UUID | None = None
    name: str = Field(min_length=3, max_length=200)
    short_name: str = Field(min_length=2, max_length=12)
    short_code: str = Field(min_length=2, max_length=6)
    type: InstituteType
    city: str = Field(min_length=2, max_length=80)
    email_domains: list[str] = Field(default_factory=list, max_length=10)
    lost_found_address: str = Field(min_length=5, max_length=300)
    lost_found_phone: str = Field(min_length=7, max_length=20)

    @field_validator("short_code")
    @classmethod
    def _code(cls, v: str) -> str:
        v = v.strip().upper()
        if not re.fullmatch(r"[A-Z0-9]{2,6}", v):
            raise ValueError("Use 2 to 6 letters or digits, e.g. QAU.")
        return v

    @field_validator("name", "short_name", "city")
    @classmethod
    def _strip(cls, v: str) -> str:
        return " ".join(v.split())

    @field_validator("lost_found_address")
    @classmethod
    def _addr(cls, v: str) -> str:
        return clean_address(v)

    @field_validator("email_domains")
    @classmethod
    def _domains(cls, v: list[str]) -> list[str]:
        return clean_domains(v)


class FocalIn(BaseModel):
    title: str | None = Field(default=None, max_length=20)
    full_name: str = Field(min_length=3, max_length=120)
    gender: str | None = Field(default=None, max_length=10)
    designation: str = Field(min_length=2, max_length=120)
    department: str = Field(min_length=2, max_length=120)
    id_type: IdType = IdType.cnic
    # Optional when updating an application: blank keeps the saved (encrypted) value.
    id_number: str | None = Field(default=None, min_length=6, max_length=20)
    mobile: str | None = Field(default=None, min_length=10, max_length=16)

    @field_validator("mobile")
    @classmethod
    def _mobile(cls, v: str | None) -> str | None:
        if v is None:
            return None
        digits = re.sub(r"[\s-]", "", v)
        if re.fullmatch(r"03\d{9}", digits):
            return "+92" + digits[1:]
        if re.fullmatch(r"\+923\d{9}", digits) or re.fullmatch(r"\+\d{8,15}", digits):
            return digits
        raise ValueError("Enter a mobile number like 0300 1234567.")

    @field_validator("id_type")
    @classmethod
    def _no_bform(cls, v: IdType) -> IdType:
        if v == IdType.bform:
            raise ValueError("Focal persons use a CNIC or passport.")
        return v


class ApplicationIn(BaseModel):
    institute: InstituteIn
    focal: FocalIn
    seats_requested: int | None = Field(default=None, ge=1, le=500)
    seats_request_reason: str | None = Field(default=None, max_length=500)


class ColourChoice(BaseModel):
    colour_hex: str = Field(pattern=HEX_RE)


class ApplicationOut(BaseModel):
    id: uuid.UUID
    status: EventInstituteStatus
    institute: dict
    focal: dict
    seats_requested: int | None
    seats_request_reason: str | None
    seat_quota: int
    join_code: str | None
    join_link: str | None
    has_logo: bool
    has_photo: bool
    colour_suggestions: dict | None
    review_note: str | None
    submitted_at: datetime | None
    approved_at: datetime | None


class ApproveIn(BaseModel):
    seat_quota: int = Field(default=50, ge=0, le=2000)
    colour_hex: str = Field(pattern=HEX_RE)
    accept_low_contrast: bool = False
    note: str | None = Field(default=None, max_length=1000)


class ReasonIn(BaseModel):
    reason: str = Field(min_length=3, max_length=1000)


class SeatsIn(BaseModel):
    seat_quota: int = Field(ge=0, le=2000)


class EmailRuleIn(BaseModel):
    require_institutional_email: bool


class ColourCheckIn(BaseModel):
    colour_hex: str = Field(pattern=HEX_RE)
    exclude_event_institute_id: uuid.UUID | None = None


class StaffLoginIn(BaseModel):
    username: str
    password: str


class SetPasswordIn(BaseModel):
    token: str
    password: str = Field(min_length=10, max_length=200)


class InstituteProfileIn(BaseModel):
    """What a focal person may change themselves (INSTITUTES_AND_FOCAL_PERSONS.md §5.7)."""

    lost_found_address: str = Field(min_length=5, max_length=300)
    lost_found_phone: str = Field(min_length=7, max_length=20)
    email_domains: list[str] = Field(default_factory=list, max_length=10)

    @field_validator("lost_found_address")
    @classmethod
    def _addr(cls, v: str) -> str:
        return clean_address(v)

    @field_validator("email_domains")
    @classmethod
    def _domains(cls, v: list[str]) -> list[str]:
        return clean_domains(v)


class SeatRequestIn(BaseModel):
    extra: int = Field(ge=1, le=500)
    reason: str = Field(min_length=3, max_length=1000)


class SeatDecisionIn(BaseModel):
    granted: int = Field(ge=0, le=2000)
    note: str | None = Field(default=None, max_length=1000)
