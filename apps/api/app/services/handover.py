"""Card hand-over, a required step (DECISIONS G5, INSTITUTES_AND_FOCAL_PERSONS.md §5.6).

The focal person either ticks students in the list or scans the printed card's QR; scanning also proves the card
in hand is the current version of their own institute's card. Only printed cards can be handed over.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import AppError
from app.models import Card, Person, Registration, StaffUser
from app.models import RegistrationStatus as RS
from app.services import audit, cards, qr
from app.services import focal as focal_svc
from app.services.keyring import get_keyring


def now() -> datetime:
    return datetime.now(UTC)


def _mark(db: Session, reg: Registration, user: StaffUser, method: str) -> None:
    reg.handed_over_at, reg.handed_over_by, reg.handed_over_method = now(), user.id, method
    audit.log(db, "card.handover", "registration", reg.id, actor_staff_id=user.id, data={"method": method})


def _check(db: Session, reg: Registration) -> str | None:
    """Reason a registration can't be handed over, or None."""
    if reg.status != RS.approved:
        return "not_approved"
    if reg.handed_over_at:
        return "already_handed_over"
    card = cards.current(db, reg.id)
    if not card or not card.first_printed_at:
        return "not_printed"
    return None


def tick(db: Session, user: StaffUser, ids: list[uuid.UUID]) -> dict:
    ei = focal_svc.my_event_institute(db, user)
    done, skipped = [], []
    for rid in dict.fromkeys(ids):
        reg = db.scalars(
            select(Registration)
            .where(Registration.id == rid, Registration.event_institute_id == ei.id)
            .with_for_update(of=Registration)
        ).first()
        reason = "not_found" if not reg else _check(db, reg)
        if reason:
            skipped.append({"id": rid, "reason": reason})
        else:
            _mark(db, reg, user, "focal_tick")
            done.append(rid)
    return {"handed_over": done, "skipped": skipped}


SCAN_MESSAGES = {
    "not_ours": "This is not a conference card.",
    "forged": "This card's QR is not genuine.",
    "unknown_issuer": "This card was not issued by this system.",
    "expired": "This card has expired.",
    "slip": "This is a paper entry slip, not a card.",
    "other_institute": "This card belongs to another institute.",
    "old_version": "This is an old version of the card. Print and hand over the current one.",
    "not_approved": "This student is not approved.",
    "already_handed_over": "Already recorded as handed over.",
    "not_printed": "This card has not been printed from the dashboard yet.",
}


def scan(db: Session, user: StaffUser, token: str) -> dict:
    ei = focal_svc.my_event_institute(db, user)
    res = qr.verify(token, get_keyring())
    if res.verdict != qr.Verdict.OK:
        raise AppError("VALIDATION", SCAN_MESSAGES[res.verdict.value], 422, {"token": res.verdict.value})
    if res.tag != qr.CARD_TAG:
        raise AppError("VALIDATION", SCAN_MESSAGES["slip"], 422, {"token": "slip"})
    p = res.payload
    reg = db.scalars(
        select(Registration)
        .where(Registration.attendee_code == p["c"], Registration.event_institute_id == ei.id)
        .with_for_update(of=Registration)
    ).first()
    if not reg:
        raise AppError("VALIDATION", SCAN_MESSAGES["other_institute"], 422, {"token": "other_institute"})
    card = cards.current(db, reg.id)
    if not card or card.token_id != p["t"]:
        raise AppError("VALIDATION", SCAN_MESSAGES["old_version"], 422, {"token": "old_version"})
    reason = _check(db, reg)
    if reason:
        raise AppError(
            "VALIDATION", SCAN_MESSAGES[reason], 409 if reason == "already_handed_over" else 422, {"token": reason}
        )
    _mark(db, reg, user, "focal_scan")
    person = db.get(Person, reg.person_id)
    return {"id": reg.id, "full_name": person.full_name, "attendee_code": reg.attendee_code}


def undo(db: Session, user: StaffUser, reg_id: uuid.UUID) -> None:
    """Correct a mistaken tick (audit-logged)."""
    ei = focal_svc.my_event_institute(db, user)
    reg = focal_svc.my_registration(db, ei, reg_id, lock=True)
    if not reg.handed_over_at:
        raise AppError("NOT_EDITABLE", "Not marked as handed over.", 409)
    reg.handed_over_at = reg.handed_over_by = reg.handed_over_method = None
    audit.log(db, "card.handover_undo", "registration", reg.id, actor_staff_id=user.id)


def pending(db: Session, user: StaffUser) -> dict:
    """Approved students whose current card is printed but not handed over, plus those not printed yet."""
    ei = focal_svc.my_event_institute(db, user)
    regs = db.scalars(
        select(Registration).where(
            Registration.event_institute_id == ei.id,
            Registration.status == RS.approved,
            Registration.handed_over_at.is_(None),
        )
    ).all()
    printed, not_printed = [], []
    for r in regs:
        c: Card | None = cards.current(db, r.id)
        row = {"id": r.id, "full_name": db.get(Person, r.person_id).full_name, "attendee_code": r.attendee_code}
        (printed if c and c.first_printed_at else not_printed).append(row)
    key = lambda x: x["full_name"].lower()  # noqa: E731
    return {"printed_not_handed_over": sorted(printed, key=key), "not_printed": sorted(not_printed, key=key)}
