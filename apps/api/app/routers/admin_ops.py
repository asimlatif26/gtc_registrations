"""Admin: registrations (search, approve on behalf, re-issue, revoke), re-issue requests, paper slips, reports."""

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import client_ip, require_admin
from app.models import RegistrationStatus, StaffRole, StaffUser
from app.services import admin_registrations as regs
from app.services import card_downloads, exports, institute_apply, slips, staff

router = APIRouter(prefix="/admin", tags=["admin: registrations, slips"])


class ReasonIn(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class SlipGenerateIn(BaseModel):
    count: int = Field(ge=1, le=slips.MAX_PER_BATCH)


class SlipVoidIn(BaseModel):
    serials: list[str] | None = Field(default=None, max_length=2000)
    all_blank: bool = False
    reason: str = Field(min_length=3, max_length=300)


@router.get("/registrations")
def search(
    q: str = "",
    institute: uuid.UUID | None = None,
    status: RegistrationStatus | None = None,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=regs.PAGE_SIZE, ge=1, le=500),
    db: Session = Depends(get_db),
    admin: StaffUser = Depends(require_admin),
    ip=Depends(client_ip),
):
    rows = regs.search(db, admin, q, institute, status, ip, offset, limit)
    db.commit()  # audit row
    return rows


@router.post("/registrations/{reg_id}/approve")
def approve(reg_id: uuid.UUID, db: Session = Depends(get_db), admin=Depends(require_admin), ip=Depends(client_ip)):
    reg = regs.approve(db, admin, reg_id, ip)
    db.commit()
    return {"id": reg.id, "status": reg.status, "attendee_code": reg.attendee_code}


@router.get("/registrations/{reg_id}/card/{side}.jpg")
def card_jpeg(
    reg_id: uuid.UUID, side: str, db: Session = Depends(get_db), admin=Depends(require_admin), ip=Depends(client_ip)
):
    return _card_file(db, admin, reg_id, side, ip)


@router.get("/registrations/{reg_id}/card.zip")
def card_zip(reg_id: uuid.UUID, db: Session = Depends(get_db), admin=Depends(require_admin), ip=Depends(client_ip)):
    return _card_file(db, admin, reg_id, "zip", ip)


def _card_file(db: Session, admin: StaffUser, reg_id: uuid.UUID, fmt: str, ip) -> Response:
    data, mime, name = card_downloads.card_file(db, admin, regs._get(db, reg_id), fmt, ip)
    db.commit()
    return Response(
        data,
        media_type=mime,
        headers={"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "private, no-store"},
    )


@router.post("/registrations/{reg_id}/reissue")
def reissue(
    reg_id: uuid.UUID,
    body: ReasonIn,
    db: Session = Depends(get_db),
    admin=Depends(require_admin),
    ip=Depends(client_ip),
):
    reg = regs.reissue(db, admin, reg_id, body.reason, ip)
    db.commit()
    return {"id": reg.id, "status": reg.status, "card_version": reg.card_version}


@router.post("/registrations/{reg_id}/revoke")
def revoke(
    reg_id: uuid.UUID,
    body: ReasonIn,
    db: Session = Depends(get_db),
    admin=Depends(require_admin),
    ip=Depends(client_ip),
):
    reg = regs.revoke(db, admin, reg_id, body.reason, ip)
    db.commit()
    return {"id": reg.id, "status": reg.status}


@router.get("/reissue-requests")
def reissue_requests(db: Session = Depends(get_db), admin: StaffUser = Depends(require_admin)):
    return regs.reissue_requests(db)


@router.get("/reports/handover")
def handover_report(db: Session = Depends(get_db), admin: StaffUser = Depends(require_admin)):
    rows = institute_apply.admin_institutes(db)
    return [
        {"id": r["id"], "short_name": r["short_name"], "name": r["name"]} | r["cards"]
        for r in sorted(rows, key=lambda r: (r["cards"]["handed_over"] - r["cards"]["approved"], r["short_name"]))
    ]


@router.get("/slips")
def slip_summary(db: Session = Depends(get_db), admin: StaffUser = Depends(require_admin)):
    return slips.summary(db)


@router.post("/slips/generate")
def slip_generate(
    body: SlipGenerateIn, db: Session = Depends(get_db), admin=Depends(require_admin), ip=Depends(client_ip)
):
    out = slips.generate(db, admin, body.count, ip)
    db.commit()
    return out


@router.get("/slips/pdf")
def slip_pdf(first: str, last: str, db: Session = Depends(get_db), admin: StaffUser = Depends(require_admin)):
    data = slips.pdf(db, first, last)
    return Response(
        data,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="GTC27_slips_{first}_{last}.pdf"',
            "Cache-Control": "no-store",
        },
    )


@router.post("/slips/void")
def slip_void(body: SlipVoidIn, db: Session = Depends(get_db), admin=Depends(require_admin), ip=Depends(client_ip)):
    n = slips.void(db, admin, body.serials, body.all_blank, body.reason, ip)
    db.commit()
    return {"voided": n}


class StaffIn(BaseModel):
    username: str = Field(min_length=5, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    name: str = Field(min_length=2, max_length=120)
    role: StaffRole
    valid_until: datetime | None = None


@router.get("/staff")
def list_staff(db: Session = Depends(get_db), admin: StaffUser = Depends(require_admin)):
    return staff.list_staff(db)


@router.post("/staff", status_code=201)
def create_staff(body: StaffIn, db: Session = Depends(get_db), admin=Depends(require_admin), ip=Depends(client_ip)):
    out = staff.create(db, admin, body.username.lower(), body.name, body.role, body.valid_until, ip)
    db.commit()
    return out


@router.post("/staff/{user_id}/deactivate")
def deactivate_staff(
    user_id: uuid.UUID, db: Session = Depends(get_db), admin=Depends(require_admin), ip=Depends(client_ip)
):
    out = staff.deactivate(db, admin, user_id, ip)
    db.commit()
    return out


@router.post("/exports/security")
def security_export(db: Session = Depends(get_db), admin: StaffUser = Depends(require_admin), ip=Depends(client_ip)):
    """Makes the password-protected file. The password is in this response only; it is never stored."""
    out = exports.security_export(db, admin, ip)
    db.commit()
    return {k: out[k] for k in ("id", "password", "rows", "file_name")}


@router.get("/exports/security/{export_id}")
def security_download(
    export_id: str, db: Session = Depends(get_db), admin: StaffUser = Depends(require_admin), ip=Depends(client_ip)
):
    data = exports.take_security_file(db, admin, export_id, ip)
    db.commit()
    return Response(
        data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="GTC27_security.xlsx"', "Cache-Control": "no-store"},
    )
