import uuid

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import client_ip, require_admin
from app.errors import AppError
from app.models import AuditLog, EventInstituteStatus, Person, StaffRole, StaffUser
from app.schemas.institutes import (
    ApplicationOut,
    ApproveIn,
    ColourCheckIn,
    EmailRuleIn,
    OtpRequest,
    ReasonIn,
    SeatDecisionIn,
    SeatsIn,
)
from app.services import audit, auth, institute_colour, seat_requests, storage
from app.services import institute_apply as svc

router = APIRouter(prefix="/admin", tags=["admin: institutes"])


@router.get("/institute-applications", response_model=list[ApplicationOut])
def queue(
    status: EventInstituteStatus | None = None, db: Session = Depends(get_db), admin: StaffUser = Depends(require_admin)
):
    return [svc.to_out(db, ei) for ei in svc.admin_list(db, status)]


@router.post("/institute-applications/on-behalf")
def on_behalf(
    body: OtpRequest, db: Session = Depends(get_db), admin: StaffUser = Depends(require_admin), ip=Depends(client_ip)
):
    """Organizers enter an institute and its focal person themselves (no email code): returns an application token
    for the focal person's email, used with the normal application endpoints. The admin still approves it as usual,
    which creates the focal person's account and issues their card (G3)."""
    email = body.email.lower()
    staff = db.scalars(select(StaffUser).where(StaffUser.email == email)).first()
    if staff and staff.role != StaffRole.focal_person:
        raise AppError("VALIDATION", "This email already belongs to a staff account.", 409, {"email": "duplicate"})
    audit.log(db, "institute.admin_entry", "event_institute", None, actor_staff_id=admin.id, ip=ip)
    db.commit()
    return {"application_token": auth.make_app_token(email)}


@router.get("/institute-applications/{ei_id}")
def detail(
    ei_id: uuid.UUID, db: Session = Depends(get_db), admin: StaffUser = Depends(require_admin), ip=Depends(client_ip)
):
    ei = svc.admin_get(db, ei_id)
    out = svc.to_out(db, ei)
    others = svc.other_active_colours(db, ei.institute_id)
    # Similarity is re-checked now: other institutes may have been approved since the logo was uploaded.
    if ei.institute.colour_suggestions:
        for s in ei.institute.colour_suggestions.get("swatches", []):
            s["similar_to"] = institute_colour.similar_institutes(s["hex"], others)
        out["colour_suggestions"] = ei.institute.colour_suggestions
    out["history"] = [
        {"at": a.at, "action": a.action, "data": a.data}
        for a in db.scalars(select(AuditLog).where(AuditLog.entity_id == str(ei.id)).order_by(AuditLog.at))
    ]
    audit.log(db, "institute_application.view", "event_institute", ei.id, actor_staff_id=admin.id, ip=ip)
    db.commit()
    return out


@router.get("/institute-applications/{ei_id}/logo.png")
def logo_png(ei_id: uuid.UUID, db: Session = Depends(get_db), admin: StaffUser = Depends(require_admin)):
    ei = svc.admin_get(db, ei_id)
    if not ei.institute.logo_key:
        raise AppError("NOT_FOUND", "No logo.", 404)
    return Response(
        storage.get(ei.institute.logo_key), media_type="image/png", headers={"Cache-Control": "private, no-store"}
    )


@router.get("/institute-applications/{ei_id}/photo.jpg")
def photo(
    ei_id: uuid.UUID, db: Session = Depends(get_db), admin: StaffUser = Depends(require_admin), ip=Depends(client_ip)
):
    from app.models import Photo

    ei = svc.admin_get(db, ei_id)
    person = db.get(Person, ei.focal_person.person_id)
    ph = db.get(Photo, person.current_photo_id) if person.current_photo_id else None
    if not ph:
        raise AppError("NOT_FOUND", "No photo.", 404)
    audit.log(db, "focal_person.photo_view", "event_institute", ei.id, actor_staff_id=admin.id, ip=ip)
    db.commit()
    return Response(
        storage.get(ph.processed_key), media_type="image/jpeg", headers={"Cache-Control": "private, no-store"}
    )


@router.post("/institute-applications/{ei_id}/approve", response_model=ApplicationOut)
def approve(
    ei_id: uuid.UUID,
    body: ApproveIn,
    db: Session = Depends(get_db),
    admin: StaffUser = Depends(require_admin),
    ip=Depends(client_ip),
):
    ei = svc.approve(db, ei_id, body, admin, ip)
    db.commit()
    return svc.to_out(db, ei)


@router.post("/institute-applications/{ei_id}/reject", response_model=ApplicationOut)
def reject(
    ei_id: uuid.UUID,
    body: ReasonIn,
    db: Session = Depends(get_db),
    admin: StaffUser = Depends(require_admin),
    ip=Depends(client_ip),
):
    ei = svc.reject(db, ei_id, body.reason, admin, ip)
    db.commit()
    return svc.to_out(db, ei)


@router.post("/institute-applications/{ei_id}/request-changes", response_model=ApplicationOut)
def request_changes(
    ei_id: uuid.UUID,
    body: ReasonIn,
    db: Session = Depends(get_db),
    admin: StaffUser = Depends(require_admin),
    ip=Depends(client_ip),
):
    ei = svc.request_changes(db, ei_id, body.reason, admin, ip)
    db.commit()
    return svc.to_out(db, ei)


@router.get("/institutes")
def institutes(db: Session = Depends(get_db), admin: StaffUser = Depends(require_admin)):
    return svc.admin_institutes(db)


@router.patch("/institutes/{ei_id}/seats")
def seats(
    ei_id: uuid.UUID,
    body: SeatsIn,
    db: Session = Depends(get_db),
    admin: StaffUser = Depends(require_admin),
    ip=Depends(client_ip),
):
    ei, used = svc.set_seats(db, ei_id, body.seat_quota, admin, ip)
    db.commit()
    return {"seat_quota": ei.seat_quota, "seats_used": used}


@router.patch("/institutes/{ei_id}/colour")
def colour(
    ei_id: uuid.UUID,
    body: ColourCheckIn,
    accept_low_contrast: bool = False,
    db: Session = Depends(get_db),
    admin: StaffUser = Depends(require_admin),
    ip=Depends(client_ip),
):
    res = svc.set_colour(db, ei_id, body.colour_hex, accept_low_contrast, admin, ip)
    db.commit()
    return res


@router.patch("/institutes/{ei_id}/email-rule")
def email_rule(
    ei_id: uuid.UUID,
    body: EmailRuleIn,
    db: Session = Depends(get_db),
    admin: StaffUser = Depends(require_admin),
    ip=Depends(client_ip),
):
    ei = svc.set_email_rule(db, ei_id, body.require_institutional_email, admin, ip)
    db.commit()
    return {"require_institutional_email": ei.institute.require_institutional_email}


@router.post("/institutes/{ei_id}/join-code/rotate")
def rotate(
    ei_id: uuid.UUID, db: Session = Depends(get_db), admin: StaffUser = Depends(require_admin), ip=Depends(client_ip)
):
    ei = svc.rotate_join_code(db, ei_id, admin, ip)
    db.commit()
    return {"join_code": ei.join_code, "join_link": svc.join_link(ei.join_code)}


@router.post("/colour-check")
def colour_check(body: ColourCheckIn, db: Session = Depends(get_db), admin: StaffUser = Depends(require_admin)):
    exclude = (
        svc.admin_get(db, body.exclude_event_institute_id).institute_id if body.exclude_event_institute_id else None
    )
    return institute_colour.check_colour(body.colour_hex, svc.other_active_colours(db, exclude))


@router.get("/seat-requests")
def list_seat_requests(
    status: str | None = "pending", db: Session = Depends(get_db), admin: StaffUser = Depends(require_admin)
):
    return seat_requests.admin_list(db, status or None)


@router.post("/seat-requests/{sr_id}/decide")
def decide_seat_request(
    sr_id: uuid.UUID,
    body: SeatDecisionIn,
    db: Session = Depends(get_db),
    admin: StaffUser = Depends(require_admin),
    ip=Depends(client_ip),
):
    out = seat_requests.decide(db, sr_id, body.granted, body.note, admin, ip)
    db.commit()
    return out
