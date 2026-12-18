"""Import every model here so Alembic autogenerate and the test schema see it."""

from app.models.audit import AuditLog
from app.models.base import Base
from app.models.event import Category, Event
from app.models.institute import (
    EventInstitute,
    EventInstituteStatus,
    FocalPerson,
    Institute,
    InstituteCatalog,
    InstituteStatus,
    InstituteType,
    SeatRequest,
)
from app.models.otp import Otp
from app.models.person import IdType, Person, Photo
from app.models.registration import (
    ApprovalRoute,
    Document,
    Registration,
    RegistrationSource,
    RegistrationStatus,
)
from app.models.staff import StaffRole, StaffSession, StaffUser

__all__ = [
    "ApprovalRoute",
    "AuditLog",
    "Base",
    "Category",
    "Document",
    "Event",
    "EventInstitute",
    "EventInstituteStatus",
    "FocalPerson",
    "IdType",
    "Institute",
    "InstituteCatalog",
    "InstituteStatus",
    "InstituteType",
    "Otp",
    "Person",
    "Photo",
    "Registration",
    "RegistrationSource",
    "RegistrationStatus",
    "SeatRequest",
    "StaffRole",
    "StaffSession",
    "StaffUser",
]
