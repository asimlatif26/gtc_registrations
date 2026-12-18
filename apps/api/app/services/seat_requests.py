"""Seat requests: a focal person asks for more seats, an admin grants all, part or none
(INSTITUTES_AND_FOCAL_PERSONS.md §3; DATA_MODEL.md seat_request). Granting raises the quota under the seat lock."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.errors import AppError
from app.models import EventInstitute, SeatRequest, StaffUser
from app.services import audit, notify, seats
from app.services import focal as focal_svc

PENDING = "pending"


def _out(sr: SeatRequest, ei: EventInstitute | None = None) -> dict:
    d = {
        "id": sr.id,
        "requested_extra": sr.requested_extra,
        "reason": sr.reason,
        "status": sr.status,
        "granted": sr.granted,
        "created_at": sr.created_at,
        "decided_at": sr.decided_at,
    }
    if ei is not None:
        d["institute"] = {"id": ei.id, "short_name": ei.institute.short_name, "name": ei.institute.name}
        d["seat_quota"] = ei.seat_quota
    return d


def create(db: Session, user: StaffUser, extra: int, reason: str, ip=None) -> dict:
    ei = focal_svc.my_event_institute(db, user, lock=True)  # serialises "one pending request" per institute
    if db.scalars(
        select(SeatRequest).where(SeatRequest.event_institute_id == ei.id, SeatRequest.status == PENDING)
    ).first():
        raise AppError("VALIDATION", "You already have a seat request waiting for the organizers.", 409)
    sr = SeatRequest(event_institute_id=ei.id, requested_extra=extra, reason=reason, status=PENDING)
    db.add(sr)
    db.flush()
    audit.log(db, "seat_request.create", "seat_request", sr.id, actor_staff_id=user.id, ip=ip, data={"extra": extra})
    return _out(sr)


def mine(db: Session, user: StaffUser) -> list[dict]:
    ei = focal_svc.my_event_institute(db, user)
    rows = db.scalars(
        select(SeatRequest).where(SeatRequest.event_institute_id == ei.id).order_by(SeatRequest.created_at.desc())
    )
    return [_out(r) for r in rows]


def admin_list(db: Session, status: str | None = PENDING) -> list[dict]:
    q = select(SeatRequest).order_by(SeatRequest.created_at)
    if status:
        q = q.where(SeatRequest.status == status)
    return [_out(r, db.get(EventInstitute, r.event_institute_id)) for r in db.scalars(q)]


def decide(db: Session, sr_id: uuid.UUID, granted: int, note: str | None, admin: StaffUser, ip=None) -> dict:
    sr = db.scalars(select(SeatRequest).where(SeatRequest.id == sr_id).with_for_update()).first()
    if not sr:
        raise AppError("NOT_FOUND", "Seat request not found.", 404)
    if sr.status != PENDING:
        raise AppError("NOT_EDITABLE", "This request has already been decided.", 409)
    ei = seats.lock_event_institute(db, sr.event_institute_id)
    old = ei.seat_quota
    ei.seat_quota = old + granted
    sr.granted = granted
    sr.status = "rejected" if granted == 0 else "approved" if granted >= sr.requested_extra else "partially_approved"
    sr.decided_by, sr.decided_at = admin.id, datetime.now(UTC)
    audit.log(
        db,
        "seat_request.decide",
        "seat_request",
        sr.id,
        actor_staff_id=admin.id,
        ip=ip,
        data={"granted": granted, "requested": sr.requested_extra, "quota_from": old, "quota_to": ei.seat_quota},
    )
    if granted:
        audit.log(
            db, "seat.quota_change", "event_institute", ei.id, actor_staff_id=admin.id, ip=ip,
            data={"from": old, "to": ei.seat_quota, "via": "seat_request"},
        )  # fmt: skip
        for _ in range(granted):  # each new seat lets one waitlisted student back to Pending
            if not focal_svc.promote_waitlist(db, ei.id):
                break
    fp_email = ei.focal_person.official_email
    verdict = {
        "approved": f"All {granted} extra seats were granted.",
        "partially_approved": f"{granted} of the {sr.requested_extra} seats you asked for were granted.",
        "rejected": "The organizers could not grant extra seats this time.",
    }[sr.status]
    notify.send_email(
        fp_email,
        f"GTC 2027: seat request for {ei.institute.short_name}",
        f"{verdict}\nYour institute now has {ei.seat_quota} seats.\n"
        + (f"\nNote from the organizers: {note}\n" if note else "")
        + f"\nDashboard: {get_settings().public_base_url}/institute",
    )
    return _out(sr, ei)
