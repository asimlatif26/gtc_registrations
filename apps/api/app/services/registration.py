"""Student registration through a join code (INSTITUTES_AND_FOCAL_PERSONS.md §4, REQUIREMENTS.md §3-4).

Flow: OTP to an institutional email -> registrant token -> create (draft) -> photo + student ID card -> submit.
Seats are not touched here: the focal person approves within seats (services/focal.py).
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.errors import AppError
from app.models import (
    Category,
    Document,
    Event,
    EventInstitute,
    FocalPerson,
    Institute,
    Person,
    Photo,
    Registration,
)
from app.models import RegistrationStatus as RS
from app.schemas.registrations import RegistrationCreate, RegistrationUpdate
from app.services import audit, auth, cnic, documents, notify, storage
from app.services import institute_apply as inst_svc
from app.services import photo as photo_svc

OTP_PURPOSE = "registration"
TOKEN_PURPOSE = "registrant"  # noqa: S105 - token scope label, not a secret
EDITABLE = {RS.draft, RS.changes_requested}
DAY_COUNT = 3  # 19, 20, 21 Jan
STATUS_MESSAGES = {
    RS.draft: "Not sent yet. Add your photo and student ID card, then submit.",
    RS.submitted: "Waiting for your focal person to review.",
    RS.waitlisted: "Your institute's seats are full. You are on the waitlist and will move up if a seat frees.",
    RS.changes_requested: "Your focal person asked for changes. Please update and submit again.",
    RS.approved: "Approved. Collect your printed card from your focal person.",
    RS.rejected: "Your registration was not approved.",
    RS.revoked: "Your registration was cancelled.",
    RS.withdrawn: "You withdrew this registration.",
}


def now() -> datetime:
    return datetime.now(UTC)


# --- Rules ---------------------------------------------------------------------------------------------------------
def email_domain(email: str) -> str:
    return email.rsplit("@", 1)[-1].strip().lower()


def domain_matches(inst: Institute, email: str) -> bool:
    """Listed domain or any subdomain of it (DECISIONS Q1): stu.qau.edu.pk matches qau.edu.pk."""
    dom = email_domain(email)
    return any(dom == d.lower() or dom.endswith("." + d.lower()) for d in inst.email_domains)


def check_email_allowed(inst: Institute, email: str) -> bool:
    """Returns whether the domain matched. Any email is accepted (DECISIONS Q1) unless the admin switched strict
    checking on for this institute; a non-matching email is then refused."""
    ok = domain_matches(inst, email)
    if not ok and inst.require_institutional_email:
        allowed = ", ".join(f"@{d}" for d in inst.email_domains) or "your institute's domain"
        raise AppError(
            "EMAIL_DOMAIN_NOT_ALLOWED",
            f"Use your {inst.short_name} email address ({allowed}).",
            422,
            {"email": "domain"},
        )
    return ok


def check_registration_open(ev: Event) -> None:
    if not get_settings().enforce_registration_window:
        return
    t = now()
    if ev.registration_opens_at and t < ev.registration_opens_at:
        raise AppError("REGISTRATION_CLOSED", "Student registration is not open yet.", 403)
    if ev.registration_closes_at and t > ev.registration_closes_at:
        raise AppError("REGISTRATION_CLOSED", "Registration has closed.", 403)


def days_to_mask(days: list[int]) -> int:
    mask = 0
    for d in days:
        if not 1 <= d <= DAY_COUNT:
            raise AppError("VALIDATION", "Pick days between 19 and 21 January.", 422, {"days": "invalid"})
        mask |= 1 << (d - 1)
    if not mask:
        raise AppError("VALIDATION", "Pick at least one day.", 422, {"days": "required"})
    return mask


def mask_to_days(mask: int) -> list[int]:
    return [d for d in range(1, DAY_COUNT + 1) if mask & (1 << (d - 1))]


def normalise_enrollment(v: str) -> str:
    return " ".join(v.split()).upper()


# --- OTP ---------------------------------------------------------------------------------------------------------
def request_otp(db: Session, email: str, join_code: str | None) -> None:
    if join_code:
        ei = inst_svc.lookup_join_code(db, join_code)
        check_registration_open(db.get(Event, ei.event_id))
        check_email_allowed(ei.institute, email)
        auth.request_otp(db, email, OTP_PURPOSE)
        return
    # Returning student: send a code only if they have a registration, but answer the same either way so the
    # endpoint can't be used to find out who registered.
    ev = inst_svc.active_event(db)
    has_reg = db.scalars(
        select(Registration.id)
        .join(Person, Person.id == Registration.person_id)
        .where(Registration.event_id == ev.id, Person.email == email)
    ).first()
    if has_reg:
        try:
            auth.request_otp(db, email, OTP_PURPOSE)
        except AppError as e:
            if e.code != "RATE_LIMITED":
                raise
            # Swallowed: a 429 only for registered emails would reveal who registered.


def verify_otp(db: Session, email: str, code: str) -> str:
    auth.verify_otp(db, email, OTP_PURPOSE, code)
    return auth.make_app_token(email, TOKEN_PURPOSE)


# --- Registrant ----------------------------------------------------------------------------------------------------
def _student_category(db: Session) -> Category:
    return db.scalars(select(Category).where(Category.code == "ST")).one()


def current(db: Session, email: str, lock: bool = False) -> Registration:
    ev = inst_svc.active_event(db)
    q = (
        select(Registration)
        .join(Person, Person.id == Registration.person_id)
        .where(Registration.event_id == ev.id, Person.email == email)
    )
    if lock:
        q = q.with_for_update(of=Registration)
    reg = db.scalars(q).first()
    if not reg:
        raise AppError("NOT_FOUND", "You have not registered yet.", 404)
    return reg


def _apply_fields(reg: Registration, person: Person, data: RegistrationUpdate) -> None:
    person.title, person.full_name, person.card_name = data.title, data.full_name, data.card_name
    person.gender, person.nationality, person.city = data.gender, data.nationality, data.city
    if data.mobile:
        person.phone_e164 = data.mobile
    reg.enrollment_no = normalise_enrollment(data.enrollment_no)
    reg.department = data.department
    reg.extra = {"programme": data.programme, "semester": data.semester}
    reg.days = days_to_mask(data.days)


def _set_id(db: Session, person: Person | None, id_type, id_number: str) -> dict:
    prot = cnic.protect(id_type, id_number)
    other = db.scalars(select(Person).where(Person.id_number_hmac == prot["id_number_hmac"])).first()
    if other and other is not person:
        raise AppError(
            "DUPLICATE_ID",
            "This ID number is already registered with a different email.",
            409,
            {"id_number": "duplicate"},
        )
    return prot


def _check_enrollment_free(db: Session, ei_id, enrollment_no: str, own_id=None) -> None:
    """Friendly early check; the partial unique index uq_registration_enrollment is the real guarantee."""
    q = select(Registration.id).where(
        Registration.event_institute_id == ei_id,
        func.upper(Registration.enrollment_no) == normalise_enrollment(enrollment_no),
        Registration.status.not_in([RS.withdrawn, RS.rejected]),
    )
    if own_id:
        q = q.where(Registration.id != own_id)
    if db.scalars(q).first():
        raise _duplicate_enrollment()


def _duplicate_enrollment() -> AppError:
    return AppError(
        "DUPLICATE_ENROLLMENT",
        "This enrollment number is already registered at your institute.",
        409,
        {"enrollment_no": "duplicate"},
    )


def _flush_unique(db: Session) -> None:
    """Flush in a savepoint so a unique violation from a concurrent insert doesn't poison the session."""
    try:
        with db.begin_nested():
            db.flush()
    except IntegrityError as e:
        msg = str(e.orig)
        if "uq_registration_enrollment" in msg:
            raise _duplicate_enrollment() from e
        if "uq_registration_event_person" in msg:
            raise AppError("ALREADY_REGISTERED", "You have already registered for this event.", 409) from e
        raise


def create(db: Session, data: RegistrationCreate, email: str, ip: str | None = None) -> Registration:
    ei: EventInstitute = inst_svc.lookup_join_code(db, data.join_code)
    ev = db.get(Event, ei.event_id)
    check_registration_open(ev)
    verified = check_email_allowed(ei.institute, email)

    person = db.scalars(select(Person).where(Person.email == email)).first()
    if person is not None:
        is_focal = db.scalars(select(FocalPerson).where(FocalPerson.person_id == person.id, FocalPerson.active)).first()
        if is_focal:
            raise AppError("VALIDATION", "Focal persons are registered through their institute, not as students.", 409)
        exists = db.scalars(
            select(Registration).where(Registration.event_id == ev.id, Registration.person_id == person.id)
        ).first()
        if exists:
            raise AppError("ALREADY_REGISTERED", "You have already registered for this event.", 409)

    _check_enrollment_free(db, ei.id, data.enrollment_no)
    prot = _set_id(db, person, data.id_type, data.id_number)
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
    reg = Registration(
        event_id=ev.id,
        person_id=person.id,
        category_id=_student_category(db).id,
        event_institute_id=ei.id,
        status=RS.draft,
        institutional_email_verified=verified,
    )
    _apply_fields(reg, person, data)
    db.add(person)
    db.flush()
    reg.person_id = person.id
    db.add(reg)
    _flush_unique(db)
    audit.log(
        db,
        "registration.create",
        "registration",
        reg.id,
        actor_email=email,
        ip=ip,
        data={"event_institute_id": str(ei.id), "institutional_email_verified": verified},
    )
    return reg


def update(db: Session, data: RegistrationUpdate, email: str, ip: str | None = None) -> Registration:
    reg = current(db, email, lock=True)
    if reg.status not in EDITABLE:
        raise AppError("NOT_EDITABLE", "Your registration can't be changed now.", 409)
    check_registration_open(db.get(Event, reg.event_id))
    _check_enrollment_free(db, reg.event_institute_id, data.enrollment_no, own_id=reg.id)
    person = db.get(Person, reg.person_id)
    if data.id_number:
        prot = _set_id(db, person, data.id_type, data.id_number)
        person.id_type = data.id_type
        person.id_number_enc, person.id_number_hmac, person.id_last4 = (
            prot["id_number_enc"],
            prot["id_number_hmac"],
            prot["id_last4"],
        )
    _apply_fields(reg, person, data)
    _flush_unique(db)
    audit.log(db, "registration.update", "registration", reg.id, actor_email=email, ip=ip)
    return reg


def upload_photo(db: Session, data: bytes, email: str, ip: str | None = None) -> None:
    reg = current(db, email, lock=True)
    if reg.status not in EDITABLE:
        raise AppError("NOT_EDITABLE", "Your registration can't be changed now.", 409)
    pp = photo_svc.process_photo(data)
    photo = Photo(
        person_id=reg.person_id,
        processed_key=storage.put("photos", pp.processed, "jpg"),
        thumb_key=storage.put("photos", pp.thumb, "jpg"),
        status="accepted",
        taken_via="upload",
    )
    db.add(photo)
    db.flush()
    reg.photo_id = photo.id
    db.get(Person, reg.person_id).current_photo_id = photo.id
    audit.log(db, "registration.photo", "registration", reg.id, actor_email=email, ip=ip)


def upload_student_card(db: Session, data: bytes, email: str, ip: str | None = None) -> None:
    reg = current(db, email, lock=True)
    if reg.status not in EDITABLE:
        raise AppError("NOT_EDITABLE", "Your registration can't be changed now.", 409)
    enc = documents.encrypt(documents.reencode_student_card(data))
    doc = Document(
        registration_id=reg.id,
        kind="student_card",
        object_key=storage.put("student-cards", enc.blob, "bin"),
        sha256=enc.sha256,
        mime=enc.mime,
        size_bytes=enc.size_bytes,
        uploaded_at=now(),
    )
    db.add(doc)
    db.flush()
    reg.student_card_doc_id = doc.id
    audit.log(db, "registration.student_card", "registration", reg.id, actor_email=email, ip=ip)


def submit(db: Session, email: str, ip: str | None = None) -> Registration:
    reg = current(db, email, lock=True)
    if reg.status not in EDITABLE:
        raise AppError("NOT_EDITABLE", "Your registration has already been sent.", 409)
    check_registration_open(db.get(Event, reg.event_id))
    missing = {}
    if not reg.photo_id:
        missing["photo"] = "required"
    if not reg.student_card_doc_id:
        missing["student_card"] = "required"
    if missing:
        raise AppError("VALIDATION", "Add your photo and student ID card before submitting.", 422, missing)
    reg.status, reg.submitted_at = RS.submitted, now()
    audit.log(db, "registration.submit", "registration", reg.id, actor_email=email, ip=ip)
    ei = db.get(EventInstitute, reg.event_institute_id)
    notify.send_email(
        email,
        "GTC 2027: registration received",
        f"We have received your registration for {ei.institute.name}.\n\n"
        "Your focal person will review it. You will get an email when they decide.\n"
        f"Check your status any time: {get_settings().public_base_url}/me",
    )
    return reg


def withdraw(db: Session, email: str, ip: str | None = None) -> Registration:
    reg = current(db, email, lock=True)
    if reg.status in {RS.withdrawn, RS.rejected, RS.revoked}:
        raise AppError("NOT_EDITABLE", "This registration is already closed.", 409)
    was_approved = reg.status == RS.approved
    reg.status = RS.withdrawn
    audit.log(
        db, "registration.withdraw", "registration", reg.id, actor_email=email, ip=ip, data={"freed_seat": was_approved}
    )
    if was_approved:
        from app.services import focal  # seat freed: promote the waitlist (avoids an import cycle)

        focal.promote_waitlist(db, reg.event_institute_id)
    return reg


# --- Output --------------------------------------------------------------------------------------------------------
def id_masked(person: Person) -> str:
    return cnic.mask_cnic(person.id_last4) if person.id_type != "passport" else f"••••{person.id_last4}"


def to_out(db: Session, reg: Registration) -> dict:
    person = db.get(Person, reg.person_id)
    ei = db.get(EventInstitute, reg.event_institute_id)
    inst = ei.institute
    return {
        "id": reg.id,
        "status": reg.status,
        "status_message": STATUS_MESSAGES[reg.status],
        "institute": {
            "name": inst.name,
            "short_name": inst.short_name,
            "colour_hex": inst.colour_hex,
            "logo_url": f"/join/{ei.join_code}/logo.png" if ei.join_code else None,
        },
        "email": person.email,
        "title": person.title,
        "full_name": person.full_name,
        "card_name": person.card_name,
        "gender": person.gender,
        "nationality": person.nationality,
        "city": person.city,
        "id_type": person.id_type,
        "id_masked": id_masked(person),
        "mobile_last4": (person.phone_e164 or "")[-4:],
        "enrollment_no": reg.enrollment_no,
        "department": reg.department,
        "programme": (reg.extra or {}).get("programme"),
        "semester": (reg.extra or {}).get("semester"),
        "days": mask_to_days(reg.days),
        "has_photo": bool(reg.photo_id),
        "has_student_card": bool(reg.student_card_doc_id),
        "institutional_email_verified": reg.institutional_email_verified,
        "review_note": reg.review_note if reg.status in {RS.changes_requested, RS.rejected} else None,
        "editable": reg.status in EDITABLE,
        "submitted_at": reg.submitted_at,
    }
