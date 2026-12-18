import re
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.models import IdType


class RegistrantOtpRequest(BaseModel):
    """With join_code: a new student. Without: a returning student signing in to /me."""

    email: EmailStr
    join_code: str | None = Field(default=None, min_length=4, max_length=12)


class RegistrantOtpVerify(BaseModel):
    email: EmailStr
    code: str = Field(min_length=6, max_length=6)


class RegistrationUpdate(BaseModel):
    """Student form (REQUIREMENTS.md §3). id_number may be left blank on edit to keep the stored one."""

    title: str | None = Field(default=None, max_length=20)
    full_name: str = Field(min_length=3, max_length=120)
    card_name: str | None = Field(default=None, max_length=40)
    gender: Literal["female", "male", "other"]
    nationality: str = Field(default="Pakistani", min_length=2, max_length=60)
    city: str = Field(min_length=2, max_length=80)
    id_type: IdType
    id_number: str | None = Field(default=None, max_length=20)
    mobile: str | None = Field(default=None, min_length=10, max_length=16)
    enrollment_no: str = Field(min_length=2, max_length=40)
    department: str = Field(min_length=2, max_length=120)
    programme: str = Field(min_length=2, max_length=80)
    semester: str = Field(min_length=1, max_length=20)
    days: list[int] = Field(default_factory=lambda: [1, 2, 3], max_length=3)

    @field_validator("full_name", "card_name", "city", "department", "programme", "semester", "nationality")
    @classmethod
    def _strip(cls, v: str | None) -> str | None:
        return " ".join(v.split()) if v is not None else None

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


class RegistrationCreate(RegistrationUpdate):
    join_code: str = Field(min_length=4, max_length=12)
    id_number: str = Field(min_length=6, max_length=20)
    mobile: str = Field(min_length=10, max_length=16)
