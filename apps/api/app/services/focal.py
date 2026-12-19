"""Focal person dashboard: review students within the institute's seats (INSTITUTES_AND_FOCAL_PERSONS.md §3, §5).

Rule 3: every function takes the signed-in StaffUser and resolves the institute from it; an institute id from the
client is never trusted. Rule 4: approvals lock the event_institute row (services/seats.py) before counting seats.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.errors import AppError
from app.models import ApprovalRoute as AR
from app.models import (
    Document,
    Event,
    EventInstitute,
    EventInstituteStatus,
    FocalPerson,
    Person,
    Photo,
    Registration,
    StaffRole,
    StaffUser,
)
from app.models import RegistrationStatus as RS
from app.services import audit, cards, codes, documents, notify, seats, storage
from app.services import institute_apply as inst_svc
from app.services import registration as reg_svc

REVIEWABLE = {RS.submitted, RS.waitlisted}


def now() -> datetime:
    return datetime.now(UTC)


# --- Scope ---------------------------------------------------------------------------------------------------------
def my_event_institute(db: Session, user: StaffUser, lock: bool = False) -> EventInstitute:
    if user.role != StaffRole.focal_person:
        raise AppError("FORBIDDEN", "Focal persons only.", 403)
    ev = inst_svc.active_event(db)
    q = (
        select(EventInstitute)
        .join(FocalPerson, FocalPerson.id == EventInstitute.focal_person_id)
        .where(
            EventInstitute.event_id == ev.id,
            EventInstitute.status == EventInstituteStatus.approved,
            FocalPerson.staff_user_id == user.id,
            FocalPerson.active,
        )
    )
    if lock:
        q = q.with_for_update(of=EventInstitute)
    ei = db.scalars(q).unique().first()
    if not ei:
        raise AppError("FORBIDDEN", "Your institute is not active for this event.", 403)
    return ei


def my_registration(db: Session, ei: EventInstitute, reg_id: uuid.UUID, lock: bool = False) -> Registration:
    q = select(Registration).where(Registration.id == reg_id, Registration.event_institute_id == ei.id)
    if lock:
        q = q.with_for_update(of=Registration)
    reg = db.scalars(q).first()
    if not reg:  # also when it belongs to another institute: don't reveal it exists
        raise AppError("NOT_FOUND", "Registration not found.", 404)
    return reg


def check_approval_open(db: Session, ei: EventInstitute) -> None:
    if not get_settings().enforce_registration_window:
        return
    ev = db.get(Event, ei.event_id)
    if ev.focal_approval_closes_at and now() > ev.focal_approval_closes_at:
        raise AppError("APPROVAL_CLOSED", "Approvals closed on 10 January. Contact the organizers.", 403)


# --- Read ----------------------------------------------------------------------------------------------------------
def counts(db: Session, ei_id: uuid.UUID) -> dict[str, int]:
    rows = db.execute(
        select(Registration.status, func.count())
        .where(Registration.event_institute_id == ei_id)
        .group_by(Registration.status)
    ).all()
    out = {s.value: 0 for s in RS}
    out.update({s.value: n for s, n in rows})
    return out


def overview(db: Session, user: StaffUser) -> dict:
    ei = my_event_institute(db, user)
    ensure_focal_registration(db, ei)  # institutes approved before focal cards existed
    ev = db.get(Event, ei.event_id)
    used = seats.seats_used(db, ei.id)
    c = counts(db, ei.id)
    return {
        "institute": {
            "name": ei.institute.name,
            "short_name": ei.institute.short_name,
            "colour_hex": ei.institute.colour_hex,
        },
        "seat_quota": ei.seat_quota,
        "seats_used": used,
        "seats_left": max(ei.seat_quota - used, 0),
        "counts": c,
        "join_code": ei.join_code,
        "join_link": inst_svc.join_link(ei.join_code),
        "require_institutional_email": ei.institute.require_institutional_email,
        "email_domains": ei.institute.email_domains,
        "approval_closes_at": ev.focal_approval_closes_at,
    }


def _row(db: Session, reg: Registration) -> dict:
    person = db.get(Person, reg.person_id)
    from app.models import Category

    return {
        "id": reg.id,
        "status": reg.status,
        "category": db.get(Category, reg.category_id).code,
        "full_name": person.full_name,
        "email": person.email,
        "enrollment_no": reg.enrollment_no,
        "department": reg.department,
        "programme": (reg.extra or {}).get("programme"),
        "semester": (reg.extra or {}).get("semester"),
        "days": reg_svc.mask_to_days(reg.days),
        "institutional_email_verified": reg.institutional_email_verified,
        "has_photo": bool(reg.photo_id),
        "has_student_card": bool(reg.student_card_doc_id),
        "attendee_code": reg.attendee_code,
        "submitted_at": reg.submitted_at,
        "waitlisted_at": reg.waitlisted_at,
        "reviewed_at": reg.reviewed_at,
        "review_note": reg.review_note,
        "handed_over_at": reg.handed_over_at,
    }


def list_registrations(db: Session, user: StaffUser, status: RS | None) -> list[dict]:
    ei = my_event_institute(db, user)
    q = select(Registration).where(Registration.event_institute_id == ei.id, Registration.status != RS.draft)
    if status:
        q = q.where(Registration.status == status)
    order = Registration.waitlisted_at if status == RS.waitlisted else Registration.submitted_at
    return [_row(db, r) for r in db.scalars(q.order_by(order.asc().nulls_last(), Registration.created_at))]


def detail(db: Session, user: StaffUser, reg_id: uuid.UUID, ip=None) -> dict:
    ei = my_event_institute(db, user)
    reg = my_registration(db, ei, reg_id)
    person = db.get(Person, reg.person_id)
    out = (
        _row(db, reg)
        | {
            "title": person.title,
            "gender": person.gender,
            "city": person.city,
            "id_type": person.id_type,
            "id_masked": reg_svc.id_masked(person),  # rule 3: last 4 only
            "mobile_last4": (person.phone_e164 or "")[-4:],  # data minimisation: spec shows no phone to focal
        }
    )
    audit.log(db, "registration.view", "registration", reg.id, actor_staff_id=user.id, ip=ip)  # rule 9
    return out


def student_card_image(db: Session, user: StaffUser, reg_id: uuid.UUID, ip=None) -> tuple[bytes, str]:
    ei = my_event_institute(db, user)
    reg = my_registration(db, ei, reg_id)
    doc = db.get(Document, reg.student_card_doc_id) if reg.student_card_doc_id else None
    if not doc:
        raise AppError("NOT_FOUND", "No student ID card uploaded.", 404)
    audit.log(db, "registration.student_card_view", "registration", reg.id, actor_staff_id=user.id, ip=ip)
    return documents.decrypt(storage.get(doc.object_key)), doc.mime


def photo_image(db: Session, user: StaffUser, reg_id: uuid.UUID, thumb: bool, ip=None) -> bytes:
    ei = my_event_institute(db, user)
    reg = my_registration(db, ei, reg_id)
    ph = db.get(Photo, reg.photo_id) if reg.photo_id else None
    if not ph:
        raise AppError("NOT_FOUND", "No photo uploaded.", 404)
    if not thumb:
        audit.log(db, "registration.photo_view", "registration", reg.id, actor_staff_id=user.id, ip=ip)
    return storage.get(ph.thumb_key if thumb else ph.processed_key)


# --- Decisions -----------------------------------------------------------------------------------------------------
def _next_attendee_code(db: Session, ei: EventInstitute) -> str:
    """Caller holds the event_institute row lock, so the per-institute sequence can't race."""
    ev = db.get(Event, ei.event_id)
    prefix = f"{ev.code}-{ei.institute.short_code}-"
    existing = db.scalars(
        select(Registration.attendee_code).where(
            Registration.event_institute_id == ei.id, Registration.attendee_code.like(f"{prefix}%")
        )
    ).all()
    seq = max((int(c.split("-")[2]) for c in existing), default=0) + 1
    return codes.attendee_code(ev.code, ei.institute.short_code, seq)


def _notify(db: Session, reg: Registration, subject: str, body: str) -> None:
    person = db.get(Person, reg.person_id)
    link = f"{get_settings().public_base_url}/me"
    notify.send_email(person.email, f"GTC 2027: {subject}", f"{body}\n\nYour registration: {link}")


def _approve_locked(db: Session, ei: EventInstitute, reg: Registration, user: StaffUser, route: AR) -> None:
    """Caller holds the event_institute lock and has checked the seat count."""
    reg.status, reg.approval_route = RS.approved, route
    reg.reviewed_by, reg.reviewed_at, reg.review_note = user.id, now(), None
    if not reg.attendee_code:
        reg.attendee_code = _next_attendee_code(db, ei)
    reg.card_version = max(reg.card_version, 1)
    db.flush()  # next attendee code in a bulk approval sees this one
    cards.issue_at_approval(db, reg, user.id)
    audit.log(
        db,
        "registration.approve",
        "registration",
        reg.id,
        actor_staff_id=user.id,
        data={"route": route.value, "attendee_code": reg.attendee_code},
    )
    _notify(db, reg, "you are approved", STATUS_TEXT_APPROVED)


STATUS_TEXT_APPROVED = (
    "Your registration is approved.\n\nCollect your printed card from your focal person before the event. "
    "Only the printed card is accepted at the gate; screenshots are not."
)


def approve(db: Session, user: StaffUser, reg_id: uuid.UUID) -> Registration:
    ei = my_event_institute(db, user)
    check_approval_open(db, ei)
    ei = seats.lock_event_institute(db, ei.id)  # rule 4: lock first, then count
    reg = my_registration(db, ei, reg_id, lock=True)
    if reg.status not in REVIEWABLE:
        raise AppError(
            "NOT_EDITABLE", f"Only pending or waitlisted students can be approved ({reg.status.value}).", 409
        )
    if seats.seats_used(db, ei.id) >= ei.seat_quota:
        raise AppError("NO_SEATS_LEFT", "All seats are used. Waitlist the student or request more seats.", 409)
    _approve_locked(db, ei, reg, user, AR.focal)
    return reg


def bulk_approve(db: Session, user: StaffUser, ids: list[uuid.UUID]) -> dict:
    ei = my_event_institute(db, user)
    check_approval_open(db, ei)
    ei = seats.lock_event_institute(db, ei.id)
    left = ei.seat_quota - seats.seats_used(db, ei.id)
    approved, skipped = [], []
    for rid in dict.fromkeys(ids):  # de-duplicate, keep order
        reg = db.scalars(
            select(Registration)
            .where(Registration.id == rid, Registration.event_institute_id == ei.id)
            .with_for_update(of=Registration)
        ).first()
        if not reg:
            skipped.append({"id": rid, "reason": "not_found"})
        elif reg.status not in REVIEWABLE:
            skipped.append({"id": rid, "reason": "not_pending"})
        elif left <= 0:
            skipped.append({"id": rid, "reason": "no_seats_left"})
        else:
            _approve_locked(db, ei, reg, user, AR.focal)
            approved.append(rid)
            left -= 1
    return {"approved": approved, "skipped": skipped, "seats_left": max(left, 0)}


def _students_only(db: Session, reg: Registration) -> None:
    """Focal persons decide on students; their own (FP) registration belongs to the admin."""
    from app.models import Category

    if db.get(Category, reg.category_id).code != "ST":
        raise AppError("FORBIDDEN", "Only the organizers can change a focal person's registration.", 403)


def _decide(db: Session, user: StaffUser, reg_id: uuid.UUID, allowed: set[RS]) -> tuple[EventInstitute, Registration]:
    ei = my_event_institute(db, user)
    check_approval_open(db, ei)
    reg = my_registration(db, ei, reg_id, lock=True)
    if reg.status not in allowed:
        raise AppError("NOT_EDITABLE", f"Not possible while the registration is {reg.status.value}.", 409)
    _students_only(db, reg)
    return ei, reg


def reject(db: Session, user: StaffUser, reg_id: uuid.UUID, reason: str) -> Registration:
    _, reg = _decide(db, user, reg_id, REVIEWABLE | {RS.changes_requested})
    reg.status, reg.reviewed_by, reg.reviewed_at, reg.review_note = RS.rejected, user.id, now(), reason
    audit.log(db, "registration.reject", "registration", reg.id, actor_staff_id=user.id)
    _notify(db, reg, "registration not approved", f"Your registration was not approved.\n\nReason: {reason}")
    return reg


def request_changes(db: Session, user: StaffUser, reg_id: uuid.UUID, reason: str) -> Registration:
    _, reg = _decide(db, user, reg_id, REVIEWABLE)
    reg.status, reg.reviewed_by, reg.reviewed_at, reg.review_note = RS.changes_requested, user.id, now(), reason
    audit.log(db, "registration.request_changes", "registration", reg.id, actor_staff_id=user.id)
    _notify(
        db,
        reg,
        "changes needed",
        f"Your focal person asked for changes:\n\n{reason}\n\nPlease update and submit again.",
    )
    return reg


def waitlist(db: Session, user: StaffUser, reg_id: uuid.UUID) -> Registration:
    _, reg = _decide(db, user, reg_id, {RS.submitted})
    reg.status, reg.waitlisted_at, reg.reviewed_by, reg.reviewed_at = RS.waitlisted, now(), user.id, now()
    audit.log(db, "registration.waitlist", "registration", reg.id, actor_staff_id=user.id)
    _notify(db, reg, "you are on the waitlist", reg_svc.STATUS_MESSAGES[RS.waitlisted])
    return reg


def revoke(db: Session, user: StaffUser, reg_id: uuid.UUID, reason: str) -> Registration:
    ei, reg = _decide(db, user, reg_id, {RS.approved})
    reg.status, reg.reviewed_by, reg.reviewed_at, reg.review_note = RS.revoked, user.id, now(), reason
    audit.log(db, "registration.revoke", "registration", reg.id, actor_staff_id=user.id, data={"freed_seat": True})
    _notify(
        db, reg, "registration cancelled", f"Your registration was cancelled by your focal person.\n\nReason: {reason}"
    )
    promote_waitlist(db, ei.id)
    return reg


def promote_waitlist(db: Session, ei_id: uuid.UUID) -> Registration | None:
    """A seat freed: the earliest waitlisted student moves back to Pending (status machine: waitlisted -> submitted).
    The focal person still approves; nobody is approved automatically."""
    nxt = db.scalars(
        select(Registration)
        .where(Registration.event_institute_id == ei_id, Registration.status == RS.waitlisted)
        .order_by(Registration.waitlisted_at.asc().nulls_last(), Registration.created_at)
        .with_for_update(of=Registration, skip_locked=True)
        .limit(1)
    ).first()
    if not nxt:
        return None
    nxt.status = RS.submitted
    audit.log(db, "registration.waitlist_promote", "registration", nxt.id)
    _notify(
        db,
        nxt,
        "a seat is free",
        "A seat became free at your institute. Your registration is back with your focal person for review.",
    )
    return nxt


# --- Institute profile and poster ------------------------------------------------------------------------------------
def profile(db: Session, user: StaffUser) -> dict:
    ei = my_event_institute(db, user)
    inst = ei.institute
    return {
        "name": inst.name,
        "short_name": inst.short_name,
        "short_code": inst.short_code,
        "colour_hex": inst.colour_hex,
        "logo_url": f"/join/{ei.join_code}/logo.png" if ei.join_code and inst.logo_key else None,
        "lost_found_address": inst.lost_found_address,
        "lost_found_phone": inst.lost_found_phone,
        "email_domains": inst.email_domains,
        "approved_count": counts(db, ei.id)["approved"],
    }


def update_profile(db: Session, user: StaffUser, address: str, phone: str, domains: list[str], ip=None) -> dict:
    """Address/phone are printed on card backs; issued cards keep their theme_snapshot (PROJECT_RULES.md §6), so the
    dashboard warns that already printed cards need a reprint to show the change."""
    ei = my_event_institute(db, user)
    inst = ei.institute
    changed = {
        k: True
        for k, old, new in (
            ("lost_found_address", inst.lost_found_address, address),
            ("lost_found_phone", inst.lost_found_phone, phone),
            ("email_domains", inst.email_domains, domains),
        )
        if old != new
    }
    inst.lost_found_address, inst.lost_found_phone, inst.email_domains = address, phone, domains
    if changed:
        audit.log(db, "institute.profile_update", "institute", inst.id, actor_staff_id=user.id, ip=ip, data=changed)
    return profile(db, user)


def poster_qr_svg(db: Session, user: StaffUser) -> str:
    """QR of the registration link for the printable A4 poster. The link is public, so no secret is involved."""
    import io

    import segno

    ei = my_event_institute(db, user)
    link = inst_svc.join_link(ei.join_code)
    if not link:
        raise AppError("NOT_FOUND", "No registration link yet.", 404)
    buf = io.BytesIO()
    # Standalone SVG (with xmlns) so it works as an <img> source, not only inline in HTML.
    segno.make(link, error="m", micro=False).save(buf, kind="svg", scale=10, border=4, xmldecl=False)
    return buf.getvalue().decode()


# --- Focal person's own card (G3: a card, no seat) -----------------------------------------------------------------
def ensure_focal_registration(db: Session, ei: EventInstitute, actor_id: uuid.UUID | None = None) -> Registration:
    """Idempotent: the active focal person's FP registration, approved by the admin route, no seat."""
    from app.models import Category

    fp = ei.focal_person
    reg = db.scalars(
        select(Registration).where(Registration.event_id == ei.event_id, Registration.person_id == fp.person_id)
    ).first()
    if reg:
        return reg
    cat = db.scalars(select(Category).where(Category.code == "FP")).one()
    person = db.get(Person, fp.person_id)
    reg = Registration(
        event_id=ei.event_id,
        person_id=fp.person_id,
        category_id=cat.id,
        event_institute_id=ei.id,
        designation=fp.designation,
        department=fp.department,
        days=7,
        photo_id=person.current_photo_id,
        status=RS.approved,
        approval_route=AR.admin,
        reviewed_by=actor_id,
        reviewed_at=now(),
        institutional_email_verified=True,
        card_version=1,
    )
    db.add(reg)
    db.flush()
    reg.attendee_code = _next_attendee_code(db, ei)
    db.flush()
    cards.issue_at_approval(db, reg, actor_id)
    audit.log(db, "registration.focal_card", "registration", reg.id, actor_staff_id=actor_id)
    return reg
