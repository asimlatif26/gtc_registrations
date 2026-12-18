"""Public, unauthenticated endpoints."""

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import client_ip
from app.errors import AppError
from app.models import Institute, InstituteStatus
from app.services import ratelimit, storage, verification
from app.services.keyring import get_keyring

router = APIRouter(prefix="/public", tags=["public"])


class PublicKey(BaseModel):
    kid: str
    alg: str
    public_key: str
    fingerprint: str


@router.get("/keys", response_model=list[PublicKey])
def public_keys() -> list[dict[str, str]]:
    """Trusted QR verification keys (public halves only) for the gate app, /verify and /gate."""
    return get_keyring().public_keys()


class VerifyIn(BaseModel):
    token: str | None = Field(default=None, max_length=400)
    code: str | None = Field(default=None, max_length=24)

    @model_validator(mode="after")
    def _one(self):
        if bool(self.token) == bool(self.code):
            raise ValueError("Send either a scanned token or an attendee code.")
        return self


@router.post("/verify")
def public_verify(body: VerifyIn, db: Session = Depends(get_db), ip=Depends(client_ip)):
    """PUBLIC_VERIFY.md: steps 1-7 only, no personal data, 20 checks per IP per hour."""
    ratelimit.hit("public_verify", ip, limit=20, window_s=3600)
    if body.token:
        res = verification.verify_token(db, body.token, check_day=False)
    else:
        res = verification.verify_code(db, body.code, check_day=False)
    return verification.public_view(db, res)


@router.get("/institutes/{short_code}/logo.png")
def institute_logo(short_code: str, db: Session = Depends(get_db)):
    """Logos are printed on every card, so they are public (unlike join codes)."""
    inst = db.scalars(
        select(Institute).where(Institute.short_code == short_code.upper(), Institute.status == InstituteStatus.active)
    ).first()
    if not inst or not inst.logo_key:
        raise AppError("NOT_FOUND", "No logo.", 404)
    return Response(
        storage.get(inst.logo_key), media_type="image/png", headers={"Cache-Control": "public, max-age=3600"}
    )
