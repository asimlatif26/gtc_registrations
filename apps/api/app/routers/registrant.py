"""Student registration (`/join/{code}` -> `/me`). Registrant identity = OTP-verified email in X-Registrant-Token."""

from fastapi import APIRouter, Depends, File, Header, UploadFile
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import client_ip
from app.errors import AppError
from app.models import Document, Photo
from app.schemas.registrations import (
    RegistrantOtpRequest,
    RegistrantOtpVerify,
    RegistrationCreate,
    RegistrationUpdate,
)
from app.services import auth, documents, storage
from app.services import registration as svc

router = APIRouter(tags=["registrant"])
MAX_UPLOAD = 8 * 1024 * 1024


def registrant_email(x_registrant_token: str = Header(...)) -> str:
    return auth.read_app_token(x_registrant_token, svc.TOKEN_PURPOSE)


async def _read(file: UploadFile) -> bytes:
    data = await file.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        raise AppError("VALIDATION", "The file is too large.", 413)
    return data


@router.post("/registrations/otp/request", status_code=204)
def otp_request(body: RegistrantOtpRequest, db: Session = Depends(get_db)):
    svc.request_otp(db, body.email, body.join_code)
    db.commit()


@router.post("/registrations/otp/verify")
def otp_verify(body: RegistrantOtpVerify, db: Session = Depends(get_db)):
    try:
        token = svc.verify_otp(db, body.email, body.code)
    finally:
        db.commit()  # keep the attempt counter even on failure
    return {"registrant_token": token}


@router.post("/me/registrations", status_code=201)
def create(
    body: RegistrationCreate, db: Session = Depends(get_db), email=Depends(registrant_email), ip=Depends(client_ip)
):
    reg = svc.create(db, body, email, ip)
    db.commit()
    return svc.to_out(db, reg)


@router.get("/me/registrations/current")
def current(db: Session = Depends(get_db), email=Depends(registrant_email)):
    return svc.to_out(db, svc.current(db, email))


@router.patch("/me/registrations/current")
def update(
    body: RegistrationUpdate, db: Session = Depends(get_db), email=Depends(registrant_email), ip=Depends(client_ip)
):
    reg = svc.update(db, body, email, ip)
    db.commit()
    return svc.to_out(db, reg)


@router.post("/me/photo", status_code=204)
async def photo(
    file: UploadFile = File(...), db: Session = Depends(get_db), email=Depends(registrant_email), ip=Depends(client_ip)
):
    svc.upload_photo(db, await _read(file), email, ip)
    db.commit()


@router.get("/me/photo.jpg")
def photo_get(db: Session = Depends(get_db), email=Depends(registrant_email)):
    reg = svc.current(db, email)
    ph = db.get(Photo, reg.photo_id) if reg.photo_id else None
    if not ph:
        raise AppError("NOT_FOUND", "No photo yet.", 404)
    return Response(storage.get(ph.processed_key), media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@router.post("/me/student-card", status_code=204)
async def student_card(
    file: UploadFile = File(...), db: Session = Depends(get_db), email=Depends(registrant_email), ip=Depends(client_ip)
):
    svc.upload_student_card(db, await _read(file), email, ip)
    db.commit()


@router.get("/me/student-card.jpg")
def student_card_get(db: Session = Depends(get_db), email=Depends(registrant_email)):
    reg = svc.current(db, email)
    doc = db.get(Document, reg.student_card_doc_id) if reg.student_card_doc_id else None
    if not doc:
        raise AppError("NOT_FOUND", "No student ID card yet.", 404)
    return Response(
        documents.decrypt(storage.get(doc.object_key)), media_type=doc.mime, headers={"Cache-Control": "no-store"}
    )


@router.post("/me/registrations/current/submit")
def submit(db: Session = Depends(get_db), email=Depends(registrant_email), ip=Depends(client_ip)):
    reg = svc.submit(db, email, ip)
    db.commit()
    return svc.to_out(db, reg)


@router.post("/me/registrations/current/withdraw")
def withdraw(db: Session = Depends(get_db), email=Depends(registrant_email), ip=Depends(client_ip)):
    reg = svc.withdraw(db, email, ip)
    db.commit()
    return svc.to_out(db, reg)
