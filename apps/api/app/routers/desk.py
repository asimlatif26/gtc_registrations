"""Help desk API (DESK_OPERATIONS.md). Desk staff and admins; walk-in approval is admin-only."""

import uuid

from fastapi import APIRouter, Depends, File, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import client_ip, current_staff, require_admin
from app.errors import AppError
from app.models import Person, Photo, Registration, StaffUser
from app.schemas.registrations import RegistrationUpdate
from app.services import desk, documents, storage
from app.services import photo as photo_svc

router = APIRouter(tags=["help desk"])
MAX_UPLOAD = 8 * 1024 * 1024


class WalkInIn(RegistrationUpdate):
    event_institute_id: uuid.UUID
    email: EmailStr
    id_number: str = Field(min_length=6, max_length=20)


class BindIn(BaseModel):
    slip_token: str | None = Field(default=None, max_length=400)
    serial: str | None = Field(default=None, max_length=8)
    registration_id: uuid.UUID
    days: list[int] = Field(min_length=1, max_length=3)
    reason: str


async def _read(file: UploadFile) -> bytes:
    data = await file.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        raise AppError("VALIDATION", "The file is too large.", 413)
    return data


def _walk_in(db: Session, reg_id: uuid.UUID) -> Registration:
    from app.models import RegistrationSource, RegistrationStatus

    reg = db.get(Registration, reg_id)
    if not reg or reg.source != RegistrationSource.onsite or reg.status != RegistrationStatus.submitted:
        raise AppError("NOT_FOUND", "Pending walk-in not found.", 404)
    return reg


@router.get("/desk/institutes")
def institutes(db: Session = Depends(get_db), user: StaffUser = Depends(current_staff)):
    return desk.approved_institutes(db, user)


@router.get("/desk/lookup")
def lookup(q: str, db: Session = Depends(get_db), user: StaffUser = Depends(current_staff), ip=Depends(client_ip)):
    out = desk.lookup(db, user, q, ip)
    db.commit()
    return out


@router.get("/desk/registrations/{reg_id}/photo.jpg")
def photo(reg_id: uuid.UUID, db: Session = Depends(get_db), user: StaffUser = Depends(current_staff)):
    desk.require_desk(user)
    reg = db.get(Registration, reg_id)
    ph = db.get(Photo, reg.photo_id) if reg and reg.photo_id else None
    if not ph:
        raise AppError("NOT_FOUND", "No photo.", 404)
    return Response(
        storage.get(ph.processed_key), media_type="image/jpeg", headers={"Cache-Control": "private, no-store"}
    )


@router.post("/desk/handovers/{reg_id}")
def handover(reg_id: uuid.UUID, db: Session = Depends(get_db), user=Depends(current_staff), ip=Depends(client_ip)):
    out = desk.handover(db, user, reg_id, ip)
    db.commit()
    return out


@router.post("/desk/slips/bind")
def bind(body: BindIn, db: Session = Depends(get_db), user=Depends(current_staff), ip=Depends(client_ip)):
    out = desk.bind_slip(db, user, body.slip_token, body.serial, body.registration_id, body.days, body.reason, ip)
    db.commit()
    return out


@router.post("/desk/walk-ins", status_code=201)
def walk_in(body: WalkInIn, db: Session = Depends(get_db), user=Depends(current_staff), ip=Depends(client_ip)):
    reg = desk.walk_in(db, user, body, ip)
    db.commit()
    return desk.row(db, reg)


@router.post("/desk/walk-ins/{reg_id}/photo", status_code=204)
async def walk_in_photo(
    reg_id: uuid.UUID, file: UploadFile = File(...), db: Session = Depends(get_db), user=Depends(current_staff)
):
    desk.require_desk(user)
    reg = _walk_in(db, reg_id)
    pp = photo_svc.process_photo(await _read(file))
    ph = Photo(
        person_id=reg.person_id,
        processed_key=storage.put("photos", pp.processed, "jpg"),
        thumb_key=storage.put("photos", pp.thumb, "jpg"),
        status="accepted",
        taken_via="desk",
    )
    db.add(ph)
    db.flush()
    reg.photo_id = ph.id
    db.get(Person, reg.person_id).current_photo_id = ph.id
    db.commit()


@router.post("/desk/walk-ins/{reg_id}/student-card", status_code=204)
async def walk_in_card(
    reg_id: uuid.UUID, file: UploadFile = File(...), db: Session = Depends(get_db), user=Depends(current_staff)
):
    from datetime import UTC, datetime

    from app.models import Document

    desk.require_desk(user)
    reg = _walk_in(db, reg_id)
    enc = documents.encrypt(documents.reencode_student_card(await _read(file)))
    doc = Document(
        registration_id=reg.id, kind="student_card", object_key=storage.put("student-cards", enc.blob, "bin"),
        sha256=enc.sha256, mime=enc.mime, size_bytes=enc.size_bytes, uploaded_at=datetime.now(UTC),
    )  # fmt: skip
    db.add(doc)
    db.flush()
    reg.student_card_doc_id = doc.id
    db.commit()


@router.get("/admin/walk-ins")
def walk_ins(db: Session = Depends(get_db), admin: StaffUser = Depends(require_admin)):
    return desk.walk_ins(db)


@router.post("/admin/walk-ins/{reg_id}/approve")
def approve_walk_in(
    reg_id: uuid.UUID, db: Session = Depends(get_db), admin=Depends(require_admin), ip=Depends(client_ip)
):
    reg = desk.approve_walk_in(db, admin, reg_id, ip)
    db.commit()
    return desk.row(db, reg)
