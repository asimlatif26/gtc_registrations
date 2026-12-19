"""Institute applications (focal person side) and admin decisions. Routers stay thin; everything is here."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.errors import AppError
from app.models import (
    Event,
    EventInstitute,
    FocalPerson,
    Institute,
    InstituteCatalog,
    InstituteStatus,
    Person,
    Photo,
    StaffRole,
    StaffUser,
)
from app.models import EventInstituteStatus as S
from app.schemas.institutes import ApplicationIn, ApproveIn
from app.services import audit, auth, cnic, codes, institute_colour, institute_logo, notify, seats, storage
from app.services import photo as photo_svc

EDITABLE = {S.draft, S.changes_requested}
OPEN_STATES = {S.draft, S.applied, S.changes_requested, S.approved}


def now() -> datetime:
    return datetime.now(UTC)


def active_event(db: Session) -> Event:
    ev = db.scalars(select(Event).where(Event.is_active)).first()
    if not ev:
        raise AppError("NOT_FOUND", "No active event.", 404)
    return ev


def _check_open(ev: Event) -> None:
    if not get_settings().enforce_application_window:
        return
    t = now()
    if ev.institute_applications_open_at and t < ev.institute_applications_open_at:
        raise AppError("REGISTRATION_CLOSED", "Institute applications are not open yet.", 403)
    if ev.registration_closes_at and t > ev.registration_closes_at:
        raise AppError("REGISTRATION_CLOSED", "Institute applications have closed.", 403)


def join_link(code: str | None) -> str | None:
    return f"{get_settings().public_base_url}/join/{code}" if code else None


def other_active_colours(db: Session, exclude_institute_id: uuid.UUID | None = None) -> list[tuple[str, str]]:
    q = select(Institute.short_name, Institute.colour_hex).where(
        Institute.status == InstituteStatus.active, Institute.colour_hex.is_not(None)
    )
    if exclude_institute_id:
        q = q.where(Institute.id != exclude_institute_id)
    return [(n, h) for n, h in db.execute(q).all()]


# --- Serialisation ----------------------------------------------------------------------------------------------
def to_out(db: Session, ei: EventInstitute) -> dict:
    inst, fp = ei.institute, ei.focal_person
    person = db.get(Person, fp.person_id)
    return {
        "id": ei.id,
        "status": ei.status,
        "institute": {
            "id": inst.id,
            "name": inst.name,
            "short_name": inst.short_name,
            "short_code": inst.short_code,
            "type": inst.type,
            "city": inst.city,
            "email_domains": inst.email_domains,
            "require_institutional_email": inst.require_institutional_email,
            "lost_found_address": inst.lost_found_address,
            "lost_found_phone": inst.lost_found_phone,
            "colour_hex": inst.colour_hex,
            "status": inst.status,
        },
        "focal": {
            "title": person.title,
            "full_name": person.full_name,
            "designation": fp.designation,
            "department": fp.department,
            "official_email": fp.official_email,
            "id_type": person.id_type,
            "id_masked": cnic.mask_cnic(person.id_last4) if person.id_type != "passport" else f"••••{person.id_last4}",
            "mobile_last4": (person.phone_e164 or "")[-4:],
        },
        "seats_requested": ei.seats_requested,
        "seats_request_reason": ei.seats_request_reason,
        "seat_quota": ei.seat_quota,
        "join_code": ei.join_code,
        "join_link": join_link(ei.join_code),
        "has_logo": bool(inst.logo_key),
        "has_photo": bool(person.current_photo_id),
        "colour_suggestions": inst.colour_suggestions,
        "review_note": ei.review_note,
        "submitted_at": ei.submitted_at,
        "approved_at": ei.approved_at,
    }


# --- Applicant ---------------------------------------------------------------------------------------------------
def get_for_applicant(db: Session, ei_id: uuid.UUID, email: str, lock: bool = False) -> EventInstitute:
    q = select(EventInstitute).where(EventInstitute.id == ei_id)
    if lock:
        q = q.with_for_update(of=EventInstitute)
    ei = db.scalars(q).unique().first()
    if not ei or ei.applicant_email.lower() != email.lower():
        raise AppError("NOT_FOUND", "Application not found.", 404)
    return ei


def mine(db: Session, email: str) -> list[EventInstitute]:
    ev = active_event(db)
    return list(
        db.scalars(
            select(EventInstitute).where(
                EventInstitute.event_id == ev.id, func.lower(EventInstitute.applicant_email) == email.lower()
            )
        ).unique()
    )


def _find_institute(db: Session, name: str) -> Institute | None:
    return db.scalars(select(Institute).where(func.lower(Institute.name) == name.lower())).first()


def _assert_institute_free(db: Session, ev: Event, inst: Institute, own_ei: EventInstitute | None = None) -> None:
    active_fp = db.scalars(select(FocalPerson).where(FocalPerson.institute_id == inst.id, FocalPerson.active)).first()
    if active_fp and (not own_ei or active_fp.id != own_ei.focal_person_id):
        raise AppError(
            "INSTITUTE_HAS_FOCAL",
            "This institute already has a focal person. Please contact the organizers if it needs to change.",
            409,
        )
    other = (
        db.scalars(
            select(EventInstitute).where(EventInstitute.event_id == ev.id, EventInstitute.institute_id == inst.id)
        )
        .unique()
        .first()
    )
    if other and (not own_ei or other.id != own_ei.id):
        if other.status in OPEN_STATES:
            raise AppError(
                "INSTITUTE_HAS_FOCAL",
                "Someone has already applied for this institute. Please contact the organizers.",
                409,
            )


def _upsert_person(db: Session, data: ApplicationIn, email: str, existing: Person | None) -> Person:
    f = data.focal
    if existing is None and (not f.id_number or not f.mobile):
        missing = {k: "required" for k, v in (("focal.id_number", f.id_number), ("focal.mobile", f.mobile)) if not v}
        raise AppError("VALIDATION", "Please fill in the highlighted fields.", 422, missing)
    by_email = db.scalars(select(Person).where(Person.email == email)).first()
    if existing and by_email and by_email is not existing:
        raise AppError("VALIDATION", "This email is already used by someone else.", 409)
    person = existing or by_email
    prot = cnic.protect(f.id_type, f.id_number) if f.id_number else None
    if prot:
        by_id = db.scalars(select(Person).where(Person.id_number_hmac == prot["id_number_hmac"])).first()
        if by_id and by_id is not person:
            raise AppError(
                "DUPLICATE_ID",
                "This ID number is already registered with a different email.",
                409,
                {"focal.id_number": "duplicate"},
            )
    elif person is None or f.id_type != person.id_type:
        raise AppError("VALIDATION", "Enter the ID number.", 422, {"focal.id_number": "required"})
    if person is None:
        person = Person(email=email, id_type=f.id_type, full_name=f.full_name, **prot)
        db.add(person)
    person.title, person.full_name, person.gender = f.title, f.full_name, f.gender
    if prot:
        person.id_type = f.id_type
        person.id_number_enc, person.id_number_hmac, person.id_last4 = (
            prot["id_number_enc"],
            prot["id_number_hmac"],
            prot["id_last4"],
        )
    if f.mobile:
        person.phone_e164 = f.mobile
    return person


def _apply_institute_fields(inst: Institute, data: ApplicationIn, hec: bool) -> None:
    i = data.institute
    inst.name, inst.short_name, inst.type, inst.city = i.name, i.short_name, i.type, i.city
    inst.email_domains = i.email_domains
    inst.lost_found_address, inst.lost_found_phone = i.lost_found_address, i.lost_found_phone
    inst.hec_recognised = hec


def _check_short_code(db: Session, code: str, inst_id: uuid.UUID | None) -> None:
    clash = db.scalars(select(Institute).where(Institute.short_code == code)).first()
    if clash and clash.id != inst_id:
        raise AppError(
            "VALIDATION",
            f"The short code {code} is taken. Please pick another.",
            409,
            {"institute.short_code": "taken"},
        )


def create_application(db: Session, data: ApplicationIn, email: str, ip: str | None = None) -> EventInstitute:
    ev = active_event(db)
    _check_open(ev)
    if any(e.status in OPEN_STATES for e in mine(db, email)):
        raise AppError("VALIDATION", "You already have an application. Open it to continue.", 409)
    hec = False
    if data.institute.catalog_id:
        cat = db.get(InstituteCatalog, data.institute.catalog_id)
        if not cat:
            raise AppError("VALIDATION", "Unknown institute.", 422, {"institute.catalog_id": "unknown"})
        hec = cat.hec_recognised
    inst = _find_institute(db, data.institute.name)
    if inst:
        _assert_institute_free(db, ev, inst)
        if inst.status == InstituteStatus.active:
            # Returning institute from an earlier event: keep its approved profile; admin reviews changes.
            pass
    _check_short_code(db, data.institute.short_code, inst.id if inst else None)
    if inst is None:
        inst = Institute(
            short_code=data.institute.short_code,
            status=InstituteStatus.pending,
            require_institutional_email=False,  # DECISIONS Q1
            email_domains=[],
        )
        db.add(inst)
    if inst.status != InstituteStatus.active:
        inst.short_code = data.institute.short_code
        _apply_institute_fields(inst, data, hec)
    person = _upsert_person(db, data, email, None)
    db.flush()
    fp = FocalPerson(
        person_id=person.id,
        institute_id=inst.id,
        designation=data.focal.designation,
        department=data.focal.department,
        official_email=email,
        active=False,
    )
    db.add(fp)
    db.flush()
    # A rejected application for this institute is reused (unique event+institute), keeping its audit history.
    ei = (
        db.scalars(
            select(EventInstitute).where(EventInstitute.event_id == ev.id, EventInstitute.institute_id == inst.id)
        )
        .unique()
        .first()
    )
    if ei is None:
        ei = EventInstitute(event_id=ev.id, institute_id=inst.id)
        db.add(ei)
    ei.focal_person_id, ei.status, ei.applicant_email = fp.id, S.draft, email
    ei.seat_quota, ei.seats_requested = get_settings().default_seat_quota, data.seats_requested
    ei.seats_request_reason, ei.review_note, ei.submitted_at = data.seats_request_reason, None, None
    try:
        db.flush()
    except IntegrityError as e:
        raise AppError("INSTITUTE_HAS_FOCAL", "Someone has already applied for this institute.", 409) from e
    audit.log(
        db,
        "institute_application.create",
        "event_institute",
        ei.id,
        actor_email=email,
        ip=ip,
        data={"institute": inst.name},
    )
    db.refresh(ei)
    return ei


def update_application(db: Session, ei_id: uuid.UUID, data: ApplicationIn, email: str, ip=None) -> EventInstitute:
    ei = get_for_applicant(db, ei_id, email, lock=True)
    if ei.status not in EDITABLE:
        raise AppError("NOT_EDITABLE", "This application can no longer be changed.", 409)
    ev = db.get(Event, ei.event_id)
    _check_open(ev)
    inst, fp = ei.institute, ei.focal_person
    if inst.status != InstituteStatus.active:
        if data.institute.name.lower() != inst.name.lower():
            other = _find_institute(db, data.institute.name)
            if other:
                raise AppError(
                    "VALIDATION",
                    "An institute with this name already exists. Contact the organizers.",
                    409,
                    {"institute.name": "exists"},
                )
        _check_short_code(db, data.institute.short_code, inst.id)
        inst.short_code = data.institute.short_code
        hec = inst.hec_recognised
        if data.institute.catalog_id:
            cat = db.get(InstituteCatalog, data.institute.catalog_id)
            hec = bool(cat and cat.hec_recognised)
        _apply_institute_fields(inst, data, hec)
    _upsert_person(db, data, email, db.get(Person, fp.person_id))
    fp.designation, fp.department = data.focal.designation, data.focal.department
    ei.seats_requested, ei.seats_request_reason = data.seats_requested, data.seats_request_reason
    audit.log(db, "institute_application.update", "event_institute", ei.id, actor_email=email, ip=ip)
    db.flush()
    return ei


def upload_logo(db: Session, ei_id: uuid.UUID, data: bytes, email: str, ip=None) -> dict:
    ei = get_for_applicant(db, ei_id, email, lock=True)
    if ei.status not in EDITABLE:
        raise AppError("NOT_EDITABLE", "This application can no longer be changed.", 409)
    inst = ei.institute
    if inst.status == InstituteStatus.active:
        raise AppError(
            "NOT_EDITABLE",
            "Your institute's logo is already approved. Change it from the institute profile after approval.",
            409,
        )
    processed = institute_logo.process_logo(data)
    inst.logo_key = storage.put("logos", processed.png, "png")
    inst.logo_vector_key = storage.put("logos", processed.svg, "svg") if processed.svg else None
    suggestions = institute_colour.suggest_colours(processed.png, other_active_colours(db, inst.id))
    suggestions["warnings"] = processed.warnings
    suggestions["applicant_choice"] = suggestions["recommended"]  # until the applicant picks another swatch
    inst.colour_suggestions = suggestions
    audit.log(db, "institute_application.logo", "event_institute", ei.id, actor_email=email, ip=ip)
    db.flush()
    return suggestions


def choose_colour(db: Session, ei_id: uuid.UUID, hex_colour: str, email: str) -> dict:
    ei = get_for_applicant(db, ei_id, email, lock=True)
    if ei.status not in EDITABLE:
        raise AppError("NOT_EDITABLE", "This application can no longer be changed.", 409)
    inst = ei.institute
    if not inst.colour_suggestions:
        raise AppError("VALIDATION", "Upload the logo first.", 422)
    check = institute_colour.check_colour(hex_colour, other_active_colours(db, inst.id))
    if not check["passes_contrast"]:
        raise AppError(
            "VALIDATION",
            "White text is hard to read on this colour. Try a darker one.",
            422,
            {"colour_hex": check["suggested_fix"]},
        )
    inst.colour_suggestions = {**inst.colour_suggestions, "applicant_choice": hex_colour.upper()}
    return check


def upload_photo(db: Session, ei_id: uuid.UUID, data: bytes, email: str, ip=None) -> None:
    """Focal person photo, processed by services/photo.py."""
    ei = get_for_applicant(db, ei_id, email, lock=True)
    if ei.status not in EDITABLE:
        raise AppError("NOT_EDITABLE", "This application can no longer be changed.", 409)
    pp = photo_svc.process_photo(data)
    person = db.get(Person, ei.focal_person.person_id)
    photo = Photo(
        person_id=person.id,
        processed_key=storage.put("photos", pp.processed, "jpg"),
        thumb_key=storage.put("photos", pp.thumb, "jpg"),
        status="accepted",
        taken_via="upload",
    )
    db.add(photo)
    db.flush()
    person.current_photo_id = photo.id
    audit.log(db, "institute_application.photo", "event_institute", ei.id, actor_email=email, ip=ip)


def submit(db: Session, ei_id: uuid.UUID, email: str, ip=None) -> EventInstitute:
    ei = get_for_applicant(db, ei_id, email, lock=True)
    if ei.status not in EDITABLE:
        raise AppError("NOT_EDITABLE", "This application has already been submitted.", 409)
    _check_open(db.get(Event, ei.event_id))
    missing = {}
    if not ei.institute.logo_key:
        missing["logo"] = "required"
    if not db.get(Person, ei.focal_person.person_id).current_photo_id:
        missing["photo"] = "required"
    if missing:
        raise AppError("VALIDATION", "Please complete the application first.", 422, missing)
    ei.status, ei.submitted_at = S.applied, now()
    audit.log(db, "institute_application.submit", "event_institute", ei.id, actor_email=email, ip=ip)
    notify.send_email(
        email,
        "GTC 2027: institute application received",
        f"We have received the application for {ei.institute.name}. The organizers will review it, "
        "usually within 24 hours, and email you the decision.",
    )
    return ei


# --- Admin -------------------------------------------------------------------------------------------------------
def admin_get(db: Session, ei_id: uuid.UUID, lock: bool = False) -> EventInstitute:
    q = select(EventInstitute).where(EventInstitute.id == ei_id)
    if lock:
        q = q.with_for_update(of=EventInstitute)
    ei = db.scalars(q).unique().first()
    if not ei:
        raise AppError("NOT_FOUND", "Application not found.", 404)
    return ei


def admin_list(db: Session, status: S | None) -> list[EventInstitute]:
    ev = active_event(db)
    q = select(EventInstitute).where(EventInstitute.event_id == ev.id)
    if status:
        q = q.where(EventInstitute.status == status)
    else:
        q = q.where(EventInstitute.status != S.draft)
    return list(db.scalars(q.order_by(EventInstitute.submitted_at.asc().nulls_last())).unique())


def _unique_join_code(db: Session, short_code: str) -> str:
    for _ in range(20):
        code = codes.new_join_code(short_code)
        if not db.scalars(select(EventInstitute.id).where(EventInstitute.join_code == code)).first():
            return code
    raise RuntimeError("could not generate a unique join code")


def approve(db: Session, ei_id: uuid.UUID, body: ApproveIn, admin: StaffUser, ip=None) -> EventInstitute:
    ei = admin_get(db, ei_id, lock=True)
    if ei.status != S.applied:
        raise AppError(
            "NOT_EDITABLE", f"Only submitted applications can be approved (this one is {ei.status.value}).", 409
        )
    inst, fp = ei.institute, ei.focal_person
    check = institute_colour.check_colour(body.colour_hex, other_active_colours(db, inst.id))
    if not check["passes_contrast"] and not body.accept_low_contrast:
        raise AppError(
            "VALIDATION", "White text fails contrast on this colour.", 422, {"colour_hex": check["suggested_fix"]}
        )
    t = now()
    inst.status = InstituteStatus.active
    inst.colour_hex = body.colour_hex.upper()
    inst.colour_confirmed_by, inst.colour_confirmed_at = admin.id, t
    fp.active = True
    try:
        db.flush()  # partial unique index: one active focal person per institute
    except IntegrityError as e:
        raise AppError("INSTITUTE_HAS_FOCAL", "This institute already has an active focal person.", 409) from e

    user = db.scalars(select(StaffUser).where(StaffUser.username == fp.official_email)).first()
    if user is None:
        user = StaffUser(
            username=fp.official_email,
            email=fp.official_email,
            role=StaffRole.focal_person,
            name=db.get(Person, fp.person_id).full_name,
            institute_id=inst.id,
            active=True,
        )
        db.add(user)
    elif user.role != StaffRole.focal_person:
        raise AppError("VALIDATION", "This email already belongs to a staff account.", 409)
    user.institute_id, user.active = inst.id, True
    setup_token = auth.issue_password_setup(user)
    db.flush()
    fp.staff_user_id = user.id

    ei.status, ei.seat_quota = S.approved, body.seat_quota
    ei.approved_by, ei.approved_at = admin.id, t
    ei.review_note = body.note
    ei.join_code, ei.join_code_rotated_at = _unique_join_code(db, inst.short_code), t
    db.flush()
    from app.services.focal import ensure_focal_registration  # late import: focal imports this module

    ensure_focal_registration(db, ei, admin.id)  # G3: the focal person's own card, no seat
    audit.log(
        db,
        "institute.approve",
        "event_institute",
        ei.id,
        actor_staff_id=admin.id,
        ip=ip,
        data={
            "seat_quota": body.seat_quota,
            "colour_hex": inst.colour_hex,
            "low_contrast_accepted": not check["passes_contrast"],
        },
    )
    base = get_settings().public_base_url
    # The setup token goes in the URL fragment, which browsers never send to servers or put in logs (rule 2).
    notify.send_email(
        fp.official_email,
        f"GTC 2027: {inst.short_name} is approved",
        f"Your application for {inst.name} has been approved with {ei.seat_quota} student seats.\n\n"
        f"1. Set your password (link valid 7 days): {base}/staff/set-password#{setup_token}\n"
        f"   Username: {fp.official_email}\n"
        f"2. Share this registration link with your students: {join_link(ei.join_code)}\n"
        f"   (join code {ei.join_code}). Student registration opens on 27 December.\n"
        f"3. Review and approve your students at {base}/institute/login\n\n"
        "Students may register with any email. Those using your institute's domain(s) "
        f"({', '.join(inst.email_domains) or 'none listed'}) are marked as institutional in your list.",
    )
    return ei


def reject(db: Session, ei_id: uuid.UUID, reason: str, admin: StaffUser, ip=None) -> EventInstitute:
    ei = admin_get(db, ei_id, lock=True)
    if ei.status not in {S.applied, S.changes_requested}:
        raise AppError("NOT_EDITABLE", "Only pending applications can be rejected.", 409)
    ei.status, ei.review_note = S.rejected, reason
    audit.log(db, "institute.reject", "event_institute", ei.id, actor_staff_id=admin.id, ip=ip)
    notify.send_email(
        ei.applicant_email,
        "GTC 2027: institute application not approved",
        f"The application for {ei.institute.name} was not approved.\n\nReason: {reason}",
    )
    return ei


def request_changes(db: Session, ei_id: uuid.UUID, reason: str, admin: StaffUser, ip=None) -> EventInstitute:
    ei = admin_get(db, ei_id, lock=True)
    if ei.status != S.applied:
        raise AppError("NOT_EDITABLE", "Only submitted applications can be sent back.", 409)
    ei.status, ei.review_note = S.changes_requested, reason
    audit.log(db, "institute.request_changes", "event_institute", ei.id, actor_staff_id=admin.id, ip=ip)
    notify.send_email(
        ei.applicant_email,
        "GTC 2027: please update your institute application",
        f"The organizers asked for changes to the application for {ei.institute.name}:\n\n{reason}\n\n"
        f"Open {get_settings().public_base_url}/institute/apply to update and resubmit.",
    )
    return ei


def _approved(db: Session, ei_id: uuid.UUID, lock=True) -> EventInstitute:
    ei = admin_get(db, ei_id, lock=lock)
    if ei.status != S.approved:
        raise AppError("NOT_EDITABLE", "The institute is not approved.", 409)
    return ei


def set_seats(db: Session, ei_id: uuid.UUID, quota: int, admin: StaffUser, ip=None) -> tuple[EventInstitute, int]:
    _approved(db, ei_id, lock=False)
    ei, old, used = seats.set_quota(db, ei_id, quota)
    audit.log(
        db,
        "seat.quota_change",
        "event_institute",
        ei.id,
        actor_staff_id=admin.id,
        ip=ip,
        data={"from": old, "to": quota, "used": used},
    )
    return ei, used


def set_colour(
    db: Session, ei_id: uuid.UUID, hex_colour: str, accept_low_contrast: bool, admin: StaffUser, ip=None
) -> dict:
    ei = _approved(db, ei_id)
    inst = ei.institute
    check = institute_colour.check_colour(hex_colour, other_active_colours(db, inst.id))
    if not check["passes_contrast"] and not accept_low_contrast:
        raise AppError(
            "VALIDATION", "White text fails contrast on this colour.", 422, {"colour_hex": check["suggested_fix"]}
        )
    old = inst.colour_hex
    inst.colour_hex, inst.colour_confirmed_by, inst.colour_confirmed_at = hex_colour.upper(), admin.id, now()
    # Issued cards keep their theme_snapshot; only new or re-issued cards use the new colour.
    audit.log(
        db,
        "institute.colour_change",
        "institute",
        inst.id,
        actor_staff_id=admin.id,
        ip=ip,
        data={"from": old, "to": inst.colour_hex},
    )
    return check


def set_email_rule(db: Session, ei_id: uuid.UUID, required: bool, admin: StaffUser, ip=None) -> EventInstitute:
    ei = admin_get(db, ei_id)
    if required and not ei.institute.email_domains:
        # Strict with no domains would refuse every student (DECISIONS Q1: domains are optional).
        raise AppError("VALIDATION", "List the institute's email domains before switching the strict rule on.", 422)
    ei.institute.require_institutional_email = required
    audit.log(
        db,
        "institute.email_rule",
        "institute",
        ei.institute_id,
        actor_staff_id=admin.id,
        ip=ip,
        data={"require_institutional_email": required},
    )
    return ei


def rotate_join_code(db: Session, ei_id: uuid.UUID, actor: StaffUser, ip=None) -> EventInstitute:
    ei = _approved(db, ei_id)
    old = ei.join_code
    ei.join_code, ei.join_code_rotated_at = _unique_join_code(db, ei.institute.short_code), now()
    audit.log(
        db,
        "institute.join_code_rotate",
        "event_institute",
        ei.id,
        actor_staff_id=actor.id,
        ip=ip,
        data={"old": old, "new": ei.join_code},
    )
    return ei


def admin_institutes(db: Session) -> list[dict]:
    rows = []
    for ei in admin_list(db, S.approved):
        rows.append(
            {
                "id": ei.id,
                "name": ei.institute.name,
                "short_name": ei.institute.short_name,
                "short_code": ei.institute.short_code,
                "colour_hex": ei.institute.colour_hex,
                "seat_quota": ei.seat_quota,
                "seats_used": seats.seats_used(db, ei.id),
                "join_code": ei.join_code,
                "require_institutional_email": ei.institute.require_institutional_email,
                "counts": _registration_counts(db, ei.id),
                "pending_seat_request": _pending_seat_request(db, ei.id),
                "cards": _card_counts(db, ei.id),
            }
        )
    return rows


def _registration_counts(db: Session, ei_id: uuid.UUID) -> dict[str, int]:
    from app.services.focal import counts  # late import: focal imports this module

    return counts(db, ei_id)


def _card_counts(db: Session, ei_id: uuid.UUID) -> dict:
    from app.services.print_jobs import card_counts

    return card_counts(db, ei_id)


def _pending_seat_request(db: Session, ei_id: uuid.UUID) -> dict | None:
    from app.models import SeatRequest

    sr = db.scalars(
        select(SeatRequest).where(SeatRequest.event_institute_id == ei_id, SeatRequest.status == "pending")
    ).first()
    return {"id": sr.id, "requested_extra": sr.requested_extra, "reason": sr.reason} if sr else None


def lookup_join_code(db: Session, code: str) -> EventInstitute:
    code = codes.normalise_join_code(code)
    ei = (
        db.scalars(select(EventInstitute).where(EventInstitute.join_code == code, EventInstitute.status == S.approved))
        .unique()
        .first()
    )
    if not ei or not db.get(Event, ei.event_id).is_active:
        raise AppError(
            "INVALID_JOIN_CODE", "This registration link is not valid. Ask your focal person for the current one.", 404
        )
    return ei
