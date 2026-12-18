"""Gate API (VERIFIER_APP.md §8) for the Android app and the web /gate backup. Gate staff and supervisors only."""

import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import client_ip, current_staff
from app.errors import AppError
from app.models import Document, Registration, StaffUser
from app.services import audit, documents, gate, storage

router = APIRouter(prefix="/verify", tags=["gate"])


class CheckIn(BaseModel):
    token: str | None = Field(default=None, max_length=400)
    code: str | None = Field(default=None, max_length=24)

    @model_validator(mode="after")
    def _one(self):
        if bool(self.token) == bool(self.code):
            raise ValueError("Send either a scanned token or an attendee code.")
        return self


class EntryIn(BaseModel):
    client_id: str = Field(min_length=8, max_length=40)
    registration_id: uuid.UUID | None = None
    card_version: int | None = None
    credential: Literal["card", "slip"]
    slip_id: uuid.UUID | None = None
    result: Literal[
        "admitted", "reentry", "denied_revoked", "denied_day", "denied_superseded", "denied_slip", "denied_invalid",
        "manual_override",
    ]  # fmt: skip
    scanned_at: datetime
    device_id: str | None = Field(default=None, max_length=64)
    offline: bool = False
    override_reason: str | None = Field(default=None, max_length=300)


class EntriesIn(BaseModel):
    entries: list[EntryIn] = Field(min_length=1, max_length=500)


class ThumbsIn(BaseModel):
    ids: list[uuid.UUID] = Field(min_length=1, max_length=200)


@router.post("/check")
def check(
    body: CheckIn, db: Session = Depends(get_db), user: StaffUser = Depends(current_staff), ip=Depends(client_ip)
):
    out = gate.check(db, user, body.token, body.code, ip)
    db.commit()  # audit row
    return out


@router.post("/entries")
def entries(body: EntriesIn, db: Session = Depends(get_db), user: StaffUser = Depends(current_staff)):
    out = gate.record(db, user, [e.model_dump() for e in body.entries])
    db.commit()
    return out


@router.get("/roster")
def roster(
    since: datetime | None = None,
    db: Session = Depends(get_db),
    user: StaffUser = Depends(current_staff),
    ip=Depends(client_ip),
):
    out = gate.roster(db, user, since, ip)
    db.commit()  # cards issued on demand + audit row
    return out


@router.post("/thumbs")
def thumbs(body: ThumbsIn, db: Session = Depends(get_db), user: StaffUser = Depends(current_staff)):
    return gate.thumbs(db, user, body.ids)


@router.get("/registrations/{reg_id}/photo.jpg")
def photo(
    reg_id: uuid.UUID, thumb: bool = False, db: Session = Depends(get_db), user: StaffUser = Depends(current_staff)
):
    return Response(
        gate.photo(db, user, reg_id, thumb), media_type="image/jpeg", headers={"Cache-Control": "private, no-store"}
    )


@router.get("/registrations/{reg_id}/student-card")
def student_card(
    reg_id: uuid.UUID, db: Session = Depends(get_db), user: StaffUser = Depends(current_staff), ip=Depends(client_ip)
):
    """Supervisor only, online only, audit-logged (SECURITY_PRIVACY.md §1)."""
    if user.role not in gate.SUPERVISOR_ROLES:
        raise AppError("FORBIDDEN", "Supervisors only.", 403)
    reg = db.get(Registration, reg_id)
    doc = db.get(Document, reg.student_card_doc_id) if reg and reg.student_card_doc_id else None
    if not doc:
        raise AppError("NOT_FOUND", "No student ID card.", 404)
    audit.log(db, "gate.student_card_view", "registration", reg.id, actor_staff_id=user.id, ip=ip)
    db.commit()
    return Response(
        documents.decrypt(storage.get(doc.object_key)), media_type=doc.mime, headers={"Cache-Control": "no-store"}
    )


@router.get("/me")
def me(user: StaffUser = Depends(current_staff)):
    gate.require_gate(user)
    return {"name": user.name, "role": user.role, "supervisor": user.role in gate.SUPERVISOR_ROLES}
