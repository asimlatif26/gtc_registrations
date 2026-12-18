"""Seat quota. Rule 4: limits are enforced inside the DB transaction with SELECT ... FOR UPDATE on event_institute.
Approving students (phase 2) must call lock_event_institute() first, then seats_used(), in the same transaction."""

import uuid

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.errors import AppError
from app.models import EventInstitute
from app.models.base import Base


def lock_event_institute(db: Session, event_institute_id: uuid.UUID) -> EventInstitute:
    ei = (
        db.scalars(
            select(EventInstitute).where(EventInstitute.id == event_institute_id).with_for_update(of=EventInstitute)
        )
        .unique()
        .first()
    )
    if not ei:
        raise AppError("NOT_FOUND", "Institute not found.", 404)
    return ei


def seats_used(db: Session, event_institute_id: uuid.UUID) -> int:
    """Approved registrations in seat-using categories. 0 until the phase 2 `registration` table exists."""
    if "registration" not in Base.metadata.tables:
        return 0
    return db.execute(
        text(
            "SELECT count(*) FROM registration r JOIN category c ON c.id = r.category_id "
            "WHERE r.event_institute_id = :ei AND r.status = 'approved' AND c.uses_seat"
        ),
        {"ei": event_institute_id},
    ).scalar_one()


def set_quota(db: Session, event_institute_id: uuid.UUID, quota: int) -> tuple[EventInstitute, int, int]:
    if quota < 0:
        raise AppError("VALIDATION", "Seat quota cannot be negative.", 422, {"seat_quota": "negative"})
    ei = lock_event_institute(db, event_institute_id)
    used = seats_used(db, ei.id)
    if quota < used:
        raise AppError(
            "QUOTA_BELOW_USED",
            f"{used} seats are already used; the quota cannot go below that.",
            409,
            {"seat_quota": f"min {used}"},
        )
    old = ei.seat_quota
    ei.seat_quota = quota
    return ei, old, used
