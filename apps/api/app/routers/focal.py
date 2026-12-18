"""Focal person dashboard API (`/focal/*`). Always scoped to the signed-in focal person's institute (rule 3)."""

import uuid

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import client_ip, require_focal
from app.models import RegistrationStatus, StaffUser
from app.schemas.institutes import InstituteProfileIn, SeatRequestIn
from app.services import focal as svc
from app.services import institute_apply, seat_requests

router = APIRouter(prefix="/focal", tags=["focal person"])


class ReasonIn(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class BulkIn(BaseModel):
    ids: list[uuid.UUID] = Field(min_length=1, max_length=500)


@router.get("/overview")
def overview(db: Session = Depends(get_db), user: StaffUser = Depends(require_focal)):
    return svc.overview(db, user)


@router.post("/join-code/rotate")
def rotate(db: Session = Depends(get_db), user: StaffUser = Depends(require_focal), ip=Depends(client_ip)):
    ei = svc.my_event_institute(db, user)
    ei = institute_apply.rotate_join_code(db, ei.id, user, ip)
    db.commit()
    return {"join_code": ei.join_code, "join_link": institute_apply.join_link(ei.join_code)}


@router.get("/registrations")
def registrations(
    status: RegistrationStatus | None = None, db: Session = Depends(get_db), user: StaffUser = Depends(require_focal)
):
    return svc.list_registrations(db, user, status)


@router.get("/registrations/{reg_id}")
def detail(reg_id: uuid.UUID, db: Session = Depends(get_db), user=Depends(require_focal), ip=Depends(client_ip)):
    out = svc.detail(db, user, reg_id, ip)
    db.commit()  # audit row
    return out


@router.get("/registrations/{reg_id}/student-card")
def student_card(reg_id: uuid.UUID, db: Session = Depends(get_db), user=Depends(require_focal), ip=Depends(client_ip)):
    data, mime = svc.student_card_image(db, user, reg_id, ip)
    db.commit()
    return Response(data, media_type=mime, headers={"Cache-Control": "private, no-store"})


@router.get("/registrations/{reg_id}/photo.jpg")
def photo(
    reg_id: uuid.UUID,
    thumb: bool = False,
    db: Session = Depends(get_db),
    user=Depends(require_focal),
    ip=Depends(client_ip),
):
    data = svc.photo_image(db, user, reg_id, thumb, ip)
    db.commit()
    return Response(data, media_type="image/jpeg", headers={"Cache-Control": "private, no-store"})


@router.post("/registrations/{reg_id}/approve")
def approve(reg_id: uuid.UUID, db: Session = Depends(get_db), user=Depends(require_focal)):
    reg = svc.approve(db, user, reg_id)
    db.commit()
    return {"id": reg.id, "status": reg.status, "attendee_code": reg.attendee_code}


@router.post("/registrations/bulk-approve")
def bulk_approve(body: BulkIn, db: Session = Depends(get_db), user=Depends(require_focal)):
    out = svc.bulk_approve(db, user, body.ids)
    db.commit()
    return out


@router.post("/registrations/{reg_id}/reject")
def reject(reg_id: uuid.UUID, body: ReasonIn, db: Session = Depends(get_db), user=Depends(require_focal)):
    reg = svc.reject(db, user, reg_id, body.reason)
    db.commit()
    return {"id": reg.id, "status": reg.status}


@router.post("/registrations/{reg_id}/request-changes")
def request_changes(reg_id: uuid.UUID, body: ReasonIn, db: Session = Depends(get_db), user=Depends(require_focal)):
    reg = svc.request_changes(db, user, reg_id, body.reason)
    db.commit()
    return {"id": reg.id, "status": reg.status}


@router.post("/registrations/{reg_id}/waitlist")
def waitlist(reg_id: uuid.UUID, db: Session = Depends(get_db), user=Depends(require_focal)):
    reg = svc.waitlist(db, user, reg_id)
    db.commit()
    return {"id": reg.id, "status": reg.status}


@router.post("/registrations/{reg_id}/revoke")
def revoke(reg_id: uuid.UUID, body: ReasonIn, db: Session = Depends(get_db), user=Depends(require_focal)):
    reg = svc.revoke(db, user, reg_id, body.reason)
    db.commit()
    return {"id": reg.id, "status": reg.status}


@router.get("/institute")
def get_profile(db: Session = Depends(get_db), user: StaffUser = Depends(require_focal)):
    return svc.profile(db, user)


@router.patch("/institute")
def patch_profile(
    body: InstituteProfileIn, db: Session = Depends(get_db), user=Depends(require_focal), ip=Depends(client_ip)
):
    out = svc.update_profile(db, user, body.lost_found_address, body.lost_found_phone, body.email_domains, ip)
    db.commit()
    return out


@router.get("/poster-qr.svg")
def poster_qr(db: Session = Depends(get_db), user: StaffUser = Depends(require_focal)):
    return Response(svc.poster_qr_svg(db, user), media_type="image/svg+xml", headers={"Cache-Control": "no-store"})


@router.get("/seat-requests")
def my_seat_requests(db: Session = Depends(get_db), user: StaffUser = Depends(require_focal)):
    return seat_requests.mine(db, user)


@router.post("/seat-requests", status_code=201)
def create_seat_request(
    body: SeatRequestIn, db: Session = Depends(get_db), user=Depends(require_focal), ip=Depends(client_ip)
):
    out = seat_requests.create(db, user, body.extra, body.reason, ip)
    db.commit()
    return out
