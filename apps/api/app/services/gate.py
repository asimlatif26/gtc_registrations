"""Gate verification for assigned personnel (VERIFIER_APP.md). Online check (web /gate and the app's "Check online"),
entry logging (idempotent for offline re-sync), and the roster the Android app keeps offline.

What a scan shows (§3, K4) comes from the database/roster, never from the QR: photo, name, institute, category,
credential, studies, enrollment no., ID last 4, days, card version, hand-over, focal person + phone, today's entries.
"""

from __future__ import annotations

import base64
import uuid
from datetime import UTC, datetime, time
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import AppError
from app.models import (
    Card,
    Category,
    EntrySlip,
    EventInstitute,
    GateEntry,
    Person,
    Photo,
    Registration,
    StaffRole,
    StaffUser,
)
from app.models import RegistrationStatus as RS
from app.services import audit, cards, storage, verification
from app.services import institute_apply as inst_svc
from app.services import registration as reg_svc

GATE_ROLES = {StaffRole.gate, StaffRole.admin, StaffRole.super_admin}
SUPERVISOR_ROLES = {StaffRole.admin, StaffRole.super_admin}
ADMIT_RESULTS = {"admitted", "reentry", "manual_override"}
DENY_FOR = {
    "revoked": "denied_revoked",
    "inactive": "denied_revoked",
    "not_today": "denied_day",
    "replaced": "denied_superseded",
    "slip_unbound": "denied_slip",
    "slip_voided": "denied_slip",
    "invalid": "denied_invalid",
    "expired": "denied_invalid",
}


def now() -> datetime:
    return datetime.now(UTC)


def day_start(t: datetime) -> datetime:
    local = t.astimezone(verification.PKT)
    return datetime.combine(local.date(), time.min, tzinfo=verification.PKT).astimezone(UTC)


def require_gate(user: StaffUser) -> None:
    if user.role not in GATE_ROLES:
        raise AppError("FORBIDDEN", "Gate staff only.", 403)


def entries_today(db: Session, reg_id: uuid.UUID, at: datetime) -> list[GateEntry]:
    return list(
        db.scalars(
            select(GateEntry)
            .where(GateEntry.registration_id == reg_id, GateEntry.event_day == day_start(at))
            .order_by(GateEntry.scanned_at)
        )
    )


def person_view(db: Session, reg: Registration) -> dict:
    """Roster / scan details for one registration (VERIFIER_APP.md §3)."""
    person = db.get(Person, reg.person_id)
    ei = db.get(EventInstitute, reg.event_institute_id)
    inst = ei.institute
    fp_person = db.get(Person, ei.focal_person.person_id)
    card = cards.current(db, reg.id)
    extra = reg.extra or {}
    return {
        "id": reg.id,
        "status": reg.status,
        "attendee_code": reg.attendee_code,
        "full_name": person.full_name,
        "card_name": person.card_name,
        "category": db.get(Category, reg.category_id).code,
        "institute": {
            "short_code": inst.short_code,
            "short_name": inst.short_name,
            "name": inst.name,
            "colour_hex": inst.colour_hex,
        },
        "department": reg.department,
        "programme": extra.get("programme") or reg.designation,
        "semester": extra.get("semester"),
        "enrollment_no": reg.enrollment_no,
        "id_type": person.id_type,
        "id_masked": reg_svc.id_masked(person),
        "days": reg.days,
        "card_version": card.version if card else None,
        "card_token_id": card.token_id if card else None,
        "handed_over": bool(reg.handed_over_at),
        "focal_person": {"name": fp_person.full_name, "phone": fp_person.phone_e164},
        "has_photo": bool(reg.photo_id),
    }


def check(
    db: Session, user: StaffUser, token: str | None, code: str | None, ip=None, at: datetime | None = None
) -> dict:
    """Online verdict with full details; nothing is logged as an entry until the staff member decides."""
    require_gate(user)
    at = at or now()
    res = (
        verification.verify_token(db, token, check_day=True, now=at)
        if token
        else verification.verify_code(db, code or "", check_day=True, now=at)
    )
    out: dict[str, Any] = {
        "result": res.result,
        "colour": res.colour,
        "message": res.message,
        "credential": res.credential,
        "slip_serial": res.slip.serial if res.slip else None,
        "slip_id": res.slip.id if res.slip else None,
        "scanned_card_version": res.card.version if res.card else None,
        "notes": [],
        "person": None,
        "entries_today": [],
        "suggested_result": DENY_FOR.get(res.result, "admitted"),
    }
    reg = res.registration
    if reg is not None:
        out["person"] = person_view(db, reg)
        today = entries_today(db, reg.id, at)
        out["entries_today"] = [{"at": e.scanned_at, "result": e.result} for e in today]
        if res.result == "valid":
            if any(e.result in ADMIT_RESULTS for e in today):
                out["notes"].append("Re-entry")  # E4: silent allow, logged
                out["suggested_result"] = "reentry"
            if res.credential == "card" and not reg.handed_over_at:
                out["notes"].append("Card not marked as handed over")  # T8: note, not a block
        audit.log(db, "gate.check", "registration", reg.id, actor_staff_id=user.id, ip=ip, data={"result": res.result})
    return out


def record(db: Session, user: StaffUser, items: list[dict]) -> dict:
    """Store entries (online or queued offline). Same client_id twice = already stored. Overrides need a supervisor."""
    require_gate(user)
    stored, duplicates = 0, 0
    for it in items:
        if db.scalars(select(GateEntry.id).where(GateEntry.client_id == it["client_id"])).first():
            duplicates += 1
            continue
        if it["result"] == "manual_override":
            if user.role not in SUPERVISOR_ROLES:
                raise AppError("FORBIDDEN", "Only a supervisor can override.", 403)
            if not (it.get("override_reason") or "").strip():
                raise AppError("VALIDATION", "Give a reason for the override.", 422, {"override_reason": "required"})
        reg = db.get(Registration, it["registration_id"]) if it.get("registration_id") else None
        db.add(
            GateEntry(
                client_id=it["client_id"],
                registration_id=reg.id if reg else None,
                card_version=it.get("card_version"),
                event_day=day_start(it["scanned_at"]),
                device_id=it.get("device_id"),
                staff_user_id=user.id,
                scanned_at=it["scanned_at"],
                received_at=now(),
                credential=it["credential"],
                slip_id=it.get("slip_id"),
                result=it["result"],
                override_reason=it.get("override_reason"),
                offline=bool(it.get("offline")),
            )
        )
        stored += 1
    db.flush()
    if stored:
        audit.log(db, "gate.entries", "gate_entry", None, actor_staff_id=user.id, data={"stored": stored})
    return {"stored": stored, "duplicates": duplicates}


def photo(db: Session, user: StaffUser, reg_id: uuid.UUID, thumb: bool) -> bytes:
    require_gate(user)
    reg = db.get(Registration, reg_id)
    ph = db.get(Photo, reg.photo_id) if reg and reg.photo_id else None
    if not ph:
        raise AppError("NOT_FOUND", "No photo.", 404)
    return storage.get(ph.thumb_key if thumb else ph.processed_key)


# --- Roster for the offline app (VERIFIER_APP.md §6) --------------------------------------------------------------
def roster(db: Session, user: StaffUser, since: datetime | None, ip=None) -> dict:
    """Approved people (full rows), people to drop (no longer approved), slip bindings and revoked card token ids.
    `since` gives a delta: only rows changed after it."""
    require_gate(user)
    ev = inst_svc.active_event(db)
    generated = now()
    q = select(Registration).where(Registration.event_id == ev.id, Registration.status != RS.draft)
    if since:
        q = q.where(Registration.updated_at > since)
    people, removed = [], []
    for reg in db.scalars(q):
        if reg.status == RS.approved and reg.attendee_code:
            cards.ensure(db, reg)  # the roster needs the current token id
            people.append(person_view(db, reg))
        else:
            removed.append(reg.id)
    sq = select(EntrySlip).where(EntrySlip.event_id == ev.id, EntrySlip.status != "blank")
    if since:
        sq = sq.where(EntrySlip.updated_at > since)
    slips = [
        {
            "token_id": s.token_id,
            "serial": s.serial,
            "status": s.status,
            "registration_id": s.registration_id,
            "valid_days": s.valid_days,
        }
        for s in db.scalars(sq)
    ]
    superseded = (
        select(Card.token_id).join(Registration).where(Registration.event_id == ev.id, Card.superseded_at.is_not(None))
    )
    if since:
        superseded = superseded.where(Card.superseded_at > since)
    audit.log(
        db,
        "gate.roster",
        "registration",
        None,
        actor_staff_id=user.id,
        ip=ip,
        data={"people": len(people), "delta": bool(since)},
    )
    return {
        "generated_at": generated,
        "event": {"code": ev.code, "starts_on": ev.starts_on, "ends_on": ev.ends_on},
        "people": people,
        "removed": removed,
        "slips": slips,
        "superseded_token_ids": list(db.scalars(superseded)),
    }


def thumbs(db: Session, user: StaffUser, ids: list[uuid.UUID]) -> list[dict]:
    """200x250 JPEG thumbnails as base64 for the offline cache, in batches requested by the app."""
    require_gate(user)
    out = []
    for rid in ids[:200]:
        reg = db.get(Registration, rid)
        ph = db.get(Photo, reg.photo_id) if reg and reg.photo_id and reg.status == RS.approved else None
        if ph and ph.thumb_key:
            out.append({"id": rid, "jpeg_b64": base64.b64encode(storage.get(ph.thumb_key)).decode()})
    return out
