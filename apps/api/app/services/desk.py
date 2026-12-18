"""Event-day help desk (DESK_OPERATIONS.md): lookup, desk hand-over, binding paper slips, walk-ins.
Desk sees ID last 4 and masked phone/email only (SECURITY_PRIVACY.md §1). Every action is audit-logged."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.errors import AppError
from app.models import (
    Category,
    EntrySlip,
    EventInstitute,
    EventInstituteStatus,
    IdType,
    Person,
    Registration,
    RegistrationSource,
    StaffRole,
    StaffUser,
)
from app.models import RegistrationStatus as RS
from app.services import audit, cards, cnic, notify, qr, verification
from app.services import institute_apply as inst_svc
from app.services import registration as reg_svc
from app.services.keyring import get_keyring

DESK_ROLES = {StaffRole.desk, StaffRole.admin, StaffRole.super_admin}
REASONS = ("walk_in", "lost_card", "correction")


def now() -> datetime:
    return datetime.now(UTC)


def require_desk(user: StaffUser) -> None:
    if user.role not in DESK_ROLES:
        raise AppError("FORBIDDEN", "Help desk staff only.", 403)


def _mask_email(e: str) -> str:
    name, _, dom = e.partition("@")
    return f"{name[:2]}•••@{dom}"


def _mask_phone(p: str | None) -> str | None:
    return f"•••••••{p[-4:]}" if p else None


def row(db: Session, reg: Registration) -> dict:
    person = db.get(Person, reg.person_id)
    ei = db.get(EventInstitute, reg.event_institute_id)
    fp = db.get(Person, ei.focal_person.person_id)
    card = cards.current(db, reg.id)
    slip = db.scalars(select(EntrySlip).where(EntrySlip.registration_id == reg.id, EntrySlip.status == "bound")).first()
    return {
        "id": reg.id,
        "status": reg.status,
        "status_label": reg_svc.STATUS_MESSAGES[reg.status],
        "category": db.get(Category, reg.category_id).code,
        "source": reg.source,
        "full_name": person.full_name,
        "email": _mask_email(person.email),
        "phone": _mask_phone(person.phone_e164),
        "id_masked": reg_svc.id_masked(person),
        "institute": ei.institute.short_name,
        "institute_name": ei.institute.name,
        "enrollment_no": reg.enrollment_no,
        "attendee_code": reg.attendee_code,
        "days": reg.days,
        "card_version": card.version if card else None,
        "printed": bool(card and card.first_printed_at),
        "handed_over_at": reg.handed_over_at,
        "handed_over_method": reg.handed_over_method,
        "slip": {"serial": slip.serial, "valid_days": slip.valid_days, "reason": slip.reason} if slip else None,
        "focal_person": {"name": fp.full_name, "phone": fp.phone_e164},  # desk calls the focal person (§1)
        "has_photo": bool(reg.photo_id),
    }


def lookup(db: Session, user: StaffUser, q: str, ip=None) -> list[dict]:
    """By CNIC/B-Form/passport (HMAC, never decrypting), attendee code, enrollment number, name, or a scanned QR."""
    require_desk(user)
    q = (q or "").strip()
    if len(q) < 3:
        raise AppError("VALIDATION", "Type at least 3 characters.", 422)
    ev = inst_svc.active_event(db)
    base = (
        select(Registration)
        .join(Person, Person.id == Registration.person_id)
        .where(Registration.event_id == ev.id, Registration.status != RS.draft)
    )
    if q.startswith(("GTC1.", "GTS1.")):
        res = verification.verify_token(db, q, check_day=False)
        regs = [res.registration] if res.registration else []
    else:
        hmacs = []
        digits = q.replace("-", "").replace(" ", "")
        if digits.isdigit() and len(digits) == 13:
            hmacs.append(cnic.id_hmac(IdType.cnic, digits))
        elif 6 <= len(digits) <= 12 and digits.isalnum():
            hmacs.append(cnic.id_hmac(IdType.passport, digits.upper()))
        like = f"%{q}%"
        conds = [
            Person.full_name.ilike(like),
            Registration.attendee_code == q.upper(),
            func.upper(Registration.enrollment_no) == q.upper(),
        ]
        if hmacs:
            conds.append(Person.id_number_hmac.in_(hmacs))
        regs = list(db.scalars(base.where(or_(*conds)).order_by(Person.full_name).limit(30)))
    out = [row(db, r) for r in regs]
    audit.log(db, "desk.lookup", "registration", None, actor_staff_id=user.id, ip=ip, data={"results": len(out)})
    return out


def handover(db: Session, user: StaffUser, reg_id: uuid.UUID, ip=None) -> dict:
    """Desk hand-over after checking CNIC + photo (DESK_OPERATIONS.md §1)."""
    require_desk(user)
    reg = db.scalars(select(Registration).where(Registration.id == reg_id).with_for_update()).first()
    if not reg or reg.status != RS.approved:
        raise AppError("NOT_EDITABLE", "Only approved registrations can be handed over.", 409)
    if reg.handed_over_at:
        raise AppError("NOT_EDITABLE", "Already handed over.", 409)
    reg.handed_over_at, reg.handed_over_by, reg.handed_over_method = now(), user.id, "desk"
    audit.log(db, "card.handover", "registration", reg.id, actor_staff_id=user.id, ip=ip, data={"method": "desk"})
    return row(db, reg)


def bind_slip(
    db: Session,
    user: StaffUser,
    slip_token: str | None,
    serial: str | None,
    reg_id: uuid.UUID,
    days: list[int],
    reason: str,
    ip=None,
) -> dict:
    """Bind a blank slip to an approved registration (§2). One active slip per person: a new one voids the old."""
    require_desk(user)
    if reason not in REASONS:
        raise AppError("VALIDATION", "Choose why the slip is issued.", 422, {"reason": "invalid"})
    mask = reg_svc.days_to_mask(days)
    if slip_token:
        v = qr.verify(slip_token.strip(), get_keyring())
        if v.verdict != qr.Verdict.OK or v.tag != qr.SLIP_TAG:
            raise AppError("VALIDATION", "That is not a genuine entry slip.", 422, {"slip": "invalid"})
        q = select(EntrySlip).where(EntrySlip.token_id == v.payload["t"])
    elif serial:
        q = select(EntrySlip).where(EntrySlip.serial == serial.strip().upper())
    else:
        raise AppError("VALIDATION", "Scan the slip or type its serial.", 422)
    slip = db.scalars(q.with_for_update()).first()
    if not slip:
        raise AppError("NOT_FOUND", "Slip not found.", 404)
    if slip.status != "blank":
        raise AppError("NOT_EDITABLE", f"Slip {slip.serial} is already {slip.status}. Take another blank slip.", 409)
    reg = db.scalars(select(Registration).where(Registration.id == reg_id).with_for_update()).first()
    if not reg or reg.status != RS.approved:
        raise AppError("NOT_EDITABLE", "The person must be approved first (walk-ins: by an admin).", 409)
    for old in db.scalars(select(EntrySlip).where(EntrySlip.registration_id == reg.id, EntrySlip.status == "bound")):
        old.status, old.voided_by, old.voided_at, old.void_reason = (
            "voided",
            user.id,
            now(),
            f"replaced by {slip.serial}",
        )
    db.flush()  # partial unique index: one bound slip per registration
    slip.status, slip.registration_id, slip.valid_days, slip.reason = "bound", reg.id, mask, reason
    slip.bound_by, slip.bound_at = user.id, now()
    reg.handed_over_at, reg.handed_over_by, reg.handed_over_method = now(), user.id, "slip"  # §2 step 4
    db.flush()  # row() below queries the bound slip (sessions don't autoflush)
    audit.log(
        db, "slip.bind", "entry_slip", slip.id, actor_staff_id=user.id, ip=ip,
        data={"serial": slip.serial, "registration_id": str(reg.id), "reason": reason, "days": mask},
    )  # fmt: skip
    return row(db, reg) | {"bound_serial": slip.serial}


# --- Walk-ins (§4): desk enters, admin approves (S5), seat rules apply -----------------------------------------------
def walk_in(db: Session, user: StaffUser, data, ip=None) -> Registration:
    require_desk(user)
    ev = inst_svc.active_event(db)
    ei = db.get(EventInstitute, data.event_institute_id)
    if not ei or ei.event_id != ev.id or ei.status != EventInstituteStatus.approved:
        raise AppError("VALIDATION", "Choose an approved institute.", 422, {"event_institute_id": "invalid"})
    email = data.email.lower()
    person = db.scalars(select(Person).where(Person.email == email)).first()
    if (
        person
        and db.scalars(
            select(Registration).where(Registration.event_id == ev.id, Registration.person_id == person.id)
        ).first()
    ):
        raise AppError("ALREADY_REGISTERED", "This person is already registered. Look them up instead.", 409)
    reg_svc._check_enrollment_free(db, ei.id, data.enrollment_no)
    prot = reg_svc._set_id(db, person, data.id_type, data.id_number)
    if person is None:
        person = Person(email=email, id_type=data.id_type, full_name=data.full_name, **prot)
        db.add(person)
    else:
        person.id_type = data.id_type
        person.id_number_enc, person.id_number_hmac, person.id_last4 = (
            prot["id_number_enc"],
            prot["id_number_hmac"],
            prot["id_last4"],
        )
    st = db.scalars(select(Category).where(Category.code == "ST")).one()
    reg = Registration(
        event_id=ev.id,
        category_id=st.id,
        event_institute_id=ei.id,
        status=RS.submitted,
        source=RegistrationSource.onsite,
        submitted_at=now(),
        institutional_email_verified=reg_svc.domain_matches(ei.institute, email),
    )
    reg_svc._apply_fields(reg, person, data)
    db.flush()
    reg.person_id = person.id
    db.add(reg)
    reg_svc._flush_unique(db)
    audit.log(
        db,
        "desk.walk_in",
        "registration",
        reg.id,
        actor_staff_id=user.id,
        ip=ip,
        data={"event_institute_id": str(ei.id)},
    )
    return reg


def walk_ins(db: Session) -> list[dict]:
    ev = inst_svc.active_event(db)
    regs = db.scalars(
        select(Registration)
        .where(Registration.event_id == ev.id, Registration.source == RegistrationSource.onsite)
        .order_by(Registration.created_at.desc())
    )
    return [row(db, r) for r in regs]


def approve_walk_in(db: Session, admin: StaffUser, reg_id: uuid.UUID, ip=None) -> Registration:
    from app.services import admin_registrations

    reg = db.get(Registration, reg_id)
    if not reg or reg.source != RegistrationSource.onsite:
        raise AppError("NOT_FOUND", "Walk-in not found.", 404)
    reg = admin_registrations.approve(db, admin, reg_id, ip)  # seat lock + quota (S5)
    person = db.get(Person, reg.person_id)
    ei = db.get(EventInstitute, reg.event_institute_id)
    notify.send_email(
        ei.focal_person.official_email,
        f"GTC 2027: walk-in approved for {ei.institute.short_name}",
        f"{person.full_name} registered at the help desk and was approved by the organizers (uses one of your seats). "
        f"They receive a paper entry slip at the desk.\n\nDashboard: {get_settings().public_base_url}/institute",
    )
    return reg


def approved_institutes(db: Session, user: StaffUser) -> list[dict]:
    require_desk(user)
    ev = inst_svc.active_event(db)
    eis = db.scalars(
        select(EventInstitute).where(
            EventInstitute.event_id == ev.id, EventInstitute.status == EventInstituteStatus.approved
        )
    ).unique()
    return sorted(
        ({"id": e.id, "short_name": e.institute.short_name, "name": e.institute.name} for e in eis),
        key=lambda x: x["short_name"],
    )
