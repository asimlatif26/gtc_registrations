"""Admin actions on any registration (API.md › Admin; REQUIREMENTS.md §4.9 corrections; DESK_OPERATIONS.md §1).

- approve on a focal person's behalf (PLAN risk "focal persons slow"), seat rules apply (rule 4)
- re-issue: new card version, old QR rejected at the gate, must be printed and handed over again
- revoke: frees the seat, waitlist moves up
Every read of a list or a person is audit-logged (rule 9); ID numbers stay masked.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.errors import AppError
from app.models import ApprovalRoute as AR
from app.models import Category, EventInstitute, Person, Registration, StaffUser
from app.models import RegistrationStatus as RS
from app.services import audit, cards, notify, seats
from app.services import focal as focal_svc
from app.services import institute_apply as inst_svc
from app.services import registration as reg_svc

PAGE_SIZE = 100


def now() -> datetime:
    return datetime.now(UTC)


def _row(db: Session, reg: Registration) -> dict:
    person = db.get(Person, reg.person_id)
    ei = db.get(EventInstitute, reg.event_institute_id)
    card = cards.current(db, reg.id)
    return {
        "id": reg.id,
        "status": reg.status,
        "category": db.get(Category, reg.category_id).code,
        "full_name": person.full_name,
        "email": person.email,
        "id_masked": reg_svc.id_masked(person),
        "institute": ei.institute.short_name,
        "event_institute_id": ei.id,
        "enrollment_no": reg.enrollment_no,
        "attendee_code": reg.attendee_code,
        "approval_route": reg.approval_route,
        "card_version": card.version if card else None,
        "printed": bool(card and card.first_printed_at),
        "handed_over_at": reg.handed_over_at,
        "reissue_requested_at": reg.reissue_requested_at,
        "reissue_request_reason": reg.reissue_request_reason,
    }


def search(
    db: Session,
    admin: StaffUser,
    q: str = "",
    ei_id: uuid.UUID | None = None,
    status: RS | None = None,
    ip=None,
    offset: int = 0,
    limit: int = PAGE_SIZE,
) -> list[dict]:
    """All non-draft registrations of the active event (no query = everyone), sorted by name, one page at a time."""
    ev = inst_svc.active_event(db)
    stmt = (
        select(Registration)
        .join(Person, Person.id == Registration.person_id)
        .where(Registration.event_id == ev.id, Registration.status != RS.draft)
    )
    if ei_id:
        stmt = stmt.where(Registration.event_institute_id == ei_id)
    if status:
        stmt = stmt.where(Registration.status == status)
    q = q.strip()
    if q:
        like = f"%{q}%"
        stmt = stmt.where(
            or_(
                Person.full_name.ilike(like),
                Person.email.ilike(like),
                Registration.attendee_code.ilike(like),
                func.upper(Registration.enrollment_no) == q.upper(),
            )
        )
    rows = [
        _row(db, r) for r in db.scalars(stmt.order_by(Person.full_name, Registration.id).offset(offset).limit(limit))
    ]
    audit.log(
        db,
        "registration.search",
        "registration",
        None,
        actor_staff_id=admin.id,
        ip=ip,
        data={"results": len(rows), "offset": offset},
    )
    return rows


def _get(db: Session, reg_id: uuid.UUID, lock: bool = False) -> Registration:
    q = select(Registration).where(Registration.id == reg_id)
    if lock:
        q = q.with_for_update(of=Registration)
    reg = db.scalars(q).first()
    if not reg:
        raise AppError("NOT_FOUND", "Registration not found.", 404)
    return reg


def _notify_focal(db: Session, reg: Registration, subject: str, body: str) -> None:
    ei = db.get(EventInstitute, reg.event_institute_id)
    notify.send_email(
        ei.focal_person.official_email,
        f"GTC 2027: {subject}",
        f"{body}\n\nDashboard: {get_settings().public_base_url}/institute",
    )


def approve(db: Session, admin: StaffUser, reg_id: uuid.UUID, ip=None) -> Registration:
    reg = _get(db, reg_id)
    ei = seats.lock_event_institute(db, reg.event_institute_id)  # rule 4: lock, then count
    reg = _get(db, reg_id, lock=True)
    if reg.status not in focal_svc.REVIEWABLE:
        raise AppError(
            "NOT_EDITABLE", f"Only pending or waitlisted registrations can be approved ({reg.status.value}).", 409
        )
    if db.get(Category, reg.category_id).uses_seat and seats.seats_used(db, ei.id) >= ei.seat_quota:
        raise AppError("NO_SEATS_LEFT", "This institute has no seats left. Raise its quota first.", 409)
    focal_svc._approve_locked(db, ei, reg, admin, AR.admin)
    person = db.get(Person, reg.person_id)
    _notify_focal(
        db, reg, "student approved by the organizers", f"The organizers approved {person.full_name} for your institute."
    )
    return reg


def reissue(db: Session, admin: StaffUser, reg_id: uuid.UUID, reason: str, ip=None) -> Registration:
    reg = _get(db, reg_id, lock=True)
    if reg.status != RS.approved:
        raise AppError("NOT_EDITABLE", "Only approved registrations can be re-issued.", 409)
    card = cards.issue(db, reg, admin.id)  # supersedes the old version: its QR is rejected from now on
    reg.handed_over_at = reg.handed_over_by = reg.handed_over_method = None
    reg.reissue_requested_at = reg.reissue_request_reason = None
    audit.log(
        db,
        "registration.reissue",
        "registration",
        reg.id,
        actor_staff_id=admin.id,
        ip=ip,
        data={"version": card.version},
    )
    person = db.get(Person, reg.person_id)
    _notify_focal(
        db,
        reg,
        f"card re-issued for {person.full_name}",
        f"The card of {person.full_name} was re-issued (version {card.version}). Reason: {reason}\n"
        "The old card no longer works at the gate. Print the new card (Print cards > Re-issued cards only) "
        "and record the hand-over again.",
    )
    return reg


def revoke(db: Session, admin: StaffUser, reg_id: uuid.UUID, reason: str, ip=None) -> Registration:
    reg = _get(db, reg_id, lock=True)
    if reg.status != RS.approved:
        raise AppError("NOT_EDITABLE", "Only approved registrations can be revoked.", 409)
    reg.status, reg.reviewed_by, reg.reviewed_at, reg.review_note = RS.revoked, admin.id, now(), reason
    audit.log(db, "registration.revoke", "registration", reg.id, actor_staff_id=admin.id, ip=ip, data={"by": "admin"})
    person = db.get(Person, reg.person_id)
    notify.send_email(
        person.email, "GTC 2027: registration cancelled", f"Your registration was cancelled.\n\nReason: {reason}"
    )
    _notify_focal(db, reg, f"registration cancelled for {person.full_name}", f"Reason: {reason}")
    focal_svc.promote_waitlist(db, reg.event_institute_id)
    return reg


def reissue_requests(db: Session) -> list[dict]:
    ev = inst_svc.active_event(db)
    regs = db.scalars(
        select(Registration)
        .where(Registration.event_id == ev.id, Registration.reissue_requested_at.is_not(None))
        .order_by(Registration.reissue_requested_at)
    )
    return [_row(db, r) for r in regs]


# --- Focal person side ---------------------------------------------------------------------------------------------
def request_reissue(db: Session, user: StaffUser, reg_id: uuid.UUID, reason: str, ip=None) -> Registration:
    ei = focal_svc.my_event_institute(db, user)
    reg = focal_svc.my_registration(db, ei, reg_id, lock=True)
    if reg.status != RS.approved:
        raise AppError("NOT_EDITABLE", "Only approved students' cards can be re-issued.", 409)
    reg.reissue_requested_at, reg.reissue_request_reason = now(), reason
    audit.log(db, "registration.reissue_request", "registration", reg.id, actor_staff_id=user.id, ip=ip)
    return reg
