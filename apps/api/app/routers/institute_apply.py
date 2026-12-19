"""Public institute application (`/institute/apply`) + catalog + join code lookup + staff password setup."""

import uuid

from fastapi import APIRouter, Depends, File, UploadFile
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import applicant_email, client_ip
from app.errors import AppError
from app.models import InstituteCatalog
from app.schemas.institutes import (
    ApplicationIn,
    ApplicationOut,
    ColourChoice,
    OtpRequest,
    OtpVerify,
    SetPasswordIn,
    StaffLoginIn,
)
from app.services import auth, storage
from app.services import institute_apply as svc

router = APIRouter(tags=["institute applications"])
MAX_UPLOAD = 8 * 1024 * 1024
OTP_PURPOSE = "institute_application"


async def _read(file: UploadFile) -> bytes:
    data = await file.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        raise AppError("VALIDATION", "The file is too large.", 413)
    return data


@router.post("/institute-applications/otp/request", status_code=204)
def otp_request(body: OtpRequest, db: Session = Depends(get_db)):
    auth.request_otp(db, body.email, OTP_PURPOSE)
    db.commit()


@router.post("/institute-applications/otp/verify")
def otp_verify(body: OtpVerify, db: Session = Depends(get_db)):
    try:
        auth.verify_otp(db, body.email, OTP_PURPOSE, body.code)
    finally:
        db.commit()  # persist attempt counter even on failure
    return {"application_token": auth.make_app_token(body.email)}


@router.get("/institutes/catalog")
def catalog(q: str = "", db: Session = Depends(get_db)):
    stmt = select(InstituteCatalog).order_by(InstituteCatalog.name).limit(20)
    if q.strip():
        stmt = stmt.where(InstituteCatalog.name.ilike(f"%{q.strip()}%"))
    return [
        {"id": c.id, "name": c.name, "city": c.city, "type": c.type, "hec_recognised": c.hec_recognised}
        for c in db.scalars(stmt)
    ]


@router.get("/institute-applications/mine", response_model=list[ApplicationOut])
def my_applications(email: str = Depends(applicant_email), db: Session = Depends(get_db)):
    return [svc.to_out(db, ei) for ei in svc.mine(db, email)]


@router.post("/institute-applications", response_model=ApplicationOut, status_code=201)
def create(
    body: ApplicationIn, email: str = Depends(applicant_email), db: Session = Depends(get_db), ip=Depends(client_ip)
):
    ei = svc.create_application(db, body, email, ip)
    db.commit()
    return svc.to_out(db, ei)


@router.put("/institute-applications/{ei_id}", response_model=ApplicationOut)
def update(
    ei_id: uuid.UUID,
    body: ApplicationIn,
    email: str = Depends(applicant_email),
    db: Session = Depends(get_db),
    ip=Depends(client_ip),
):
    ei = svc.update_application(db, ei_id, body, email, ip)
    db.commit()
    return svc.to_out(db, ei)


@router.post("/institute-applications/{ei_id}/logo")
async def logo(
    ei_id: uuid.UUID,
    file: UploadFile = File(...),
    email: str = Depends(applicant_email),
    db: Session = Depends(get_db),
    ip=Depends(client_ip),
):
    res = svc.upload_logo(db, ei_id, await _read(file), email, ip)
    db.commit()
    return res


@router.get("/institute-applications/{ei_id}/logo.png")
def logo_png(ei_id: uuid.UUID, email: str = Depends(applicant_email), db: Session = Depends(get_db)):
    ei = svc.get_for_applicant(db, ei_id, email)
    if not ei.institute.logo_key:
        raise AppError("NOT_FOUND", "No logo yet.", 404)
    return Response(
        storage.get(ei.institute.logo_key), media_type="image/png", headers={"Cache-Control": "private, no-store"}
    )


@router.post("/institute-applications/{ei_id}/colour")
def colour(ei_id: uuid.UUID, body: ColourChoice, email: str = Depends(applicant_email), db: Session = Depends(get_db)):
    res = svc.choose_colour(db, ei_id, body.colour_hex, email)
    db.commit()
    return res


@router.post("/institute-applications/{ei_id}/photo", status_code=204)
async def photo(
    ei_id: uuid.UUID,
    file: UploadFile = File(...),
    email: str = Depends(applicant_email),
    db: Session = Depends(get_db),
    ip=Depends(client_ip),
):
    svc.upload_photo(db, ei_id, await _read(file), email, ip)
    db.commit()


@router.post("/institute-applications/{ei_id}/submit", response_model=ApplicationOut)
def submit(
    ei_id: uuid.UUID, email: str = Depends(applicant_email), db: Session = Depends(get_db), ip=Depends(client_ip)
):
    ei = svc.submit(db, ei_id, email, ip)
    db.commit()
    return svc.to_out(db, ei)


@router.get("/join/{code}")
def join(code: str, db: Session = Depends(get_db)):
    ei = svc.lookup_join_code(db, code)
    i = ei.institute
    return {
        "institute": i.name,
        "short_name": i.short_name,
        "colour_hex": i.colour_hex,
        "logo_url": f"/join/{ei.join_code}/logo.png",
        "require_institutional_email": i.require_institutional_email,
        "email_domains": i.email_domains,
    }


@router.get("/join/{code}/logo.png")
def join_logo(code: str, db: Session = Depends(get_db)):
    ei = svc.lookup_join_code(db, code)
    return Response(
        storage.get(ei.institute.logo_key), media_type="image/png", headers={"Cache-Control": "public, max-age=300"}
    )


@router.post("/auth/staff/login")
def staff_login(body: StaffLoginIn, db: Session = Depends(get_db)):
    token = auth.login(db, body.username, body.password)
    user = auth.staff_for_token(db, token)
    db.commit()
    # role lets the sign-in pages send each account to its own area (organizers, focal persons, desk, gate)
    return {"access_token": token, "token_type": "bearer", "role": user.role.value}


@router.post("/auth/staff/set-password", status_code=204)
def staff_set_password(body: SetPasswordIn, db: Session = Depends(get_db)):
    auth.set_password_with_token(db, body.token, body.password)
    db.commit()
