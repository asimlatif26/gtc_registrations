"""Email OTP for public applicants, short-lived application tokens, staff passwords and sessions.
Staff TOTP (PROJECT_RULES.md §2) is not done yet: password only for now."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from datetime import UTC, datetime, timedelta

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.errors import AppError
from app.models import Otp, StaffSession, StaffUser
from app.services import notify

_ph = PasswordHasher()
APP_TOKEN_TTL_S = 6 * 3600
SESSION_TTL = timedelta(hours=12)


def _now() -> datetime:
    return datetime.now(UTC)


def sha256(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


# --- Email OTP -------------------------------------------------------------------------------------------------
def request_otp(db: Session, email: str, purpose: str) -> None:
    s = get_settings()
    recent = db.scalars(
        select(Otp).where(Otp.email == email, Otp.purpose == purpose, Otp.created_at > _now() - timedelta(minutes=1))
    ).first()
    if recent:
        raise AppError("RATE_LIMITED", "Please wait a minute before asking for another code.", 429)
    code = f"{secrets.randbelow(10**6):06d}"
    db.add(
        Otp(
            email=email,
            purpose=purpose,
            code_hash=sha256(f"{email.lower()}:{code}"),
            expires_at=_now() + timedelta(minutes=s.otp_ttl_minutes),
        )
    )
    notify.send_email(
        email, "Your GTC 2027 verification code", f"Your code is {code}. It expires in {s.otp_ttl_minutes} minutes."
    )


def verify_otp(db: Session, email: str, purpose: str, code: str) -> None:
    s = get_settings()
    otp = db.scalars(
        select(Otp)
        .where(Otp.email == email, Otp.purpose == purpose, Otp.consumed_at.is_(None))
        .order_by(Otp.created_at.desc())
        .with_for_update()
    ).first()
    if not otp or otp.expires_at < _now() or otp.attempts >= s.otp_max_attempts:
        raise AppError("VALIDATION", "The code has expired. Please ask for a new one.", 422, {"code": "expired"})
    otp.attempts += 1
    if not hmac.compare_digest(otp.code_hash, sha256(f"{email.lower()}:{code.strip()}")):
        db.flush()
        raise AppError("VALIDATION", "The code is not correct.", 422, {"code": "invalid"})
    otp.consumed_at = _now()


# --- Application token (proves the applicant verified their email) ---------------------------------------------
def make_app_token(email: str) -> str:
    payload = base64.urlsafe_b64encode(
        json.dumps({"e": email.lower(), "x": int(time.time()) + APP_TOKEN_TTL_S}).encode()
    ).decode()
    sig = hmac.new(get_settings().app_token_secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return f"{payload}.{sig}"


def read_app_token(token: str) -> str:
    try:
        payload, sig = token.rsplit(".", 1)
        good = hmac.new(get_settings().app_token_secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, good):
            raise ValueError
        data = json.loads(base64.urlsafe_b64decode(payload))
        if data["x"] < time.time():
            raise ValueError
        return data["e"]
    except Exception:
        raise AppError("FORBIDDEN", "Please verify your email again.", 401) from None


# --- Staff -----------------------------------------------------------------------------------------------------
def hash_password(pw: str) -> str:
    if len(pw) < 10:
        raise AppError("VALIDATION", "Use at least 10 characters.", 422, {"password": "too_short"})
    return _ph.hash(pw)


def login(db: Session, username: str, password: str) -> str:
    user = db.scalars(select(StaffUser).where(StaffUser.username == username, StaffUser.active)).first()
    try:
        ok = bool(user and user.password_hash and _ph.verify(user.password_hash, password))
    except VerifyMismatchError:
        ok = False
    if not ok or (user.valid_until and user.valid_until < _now()):
        raise AppError("FORBIDDEN", "Wrong username or password.", 401)
    token = secrets.token_urlsafe(32)
    db.add(StaffSession(staff_user_id=user.id, token_hash=sha256(token), expires_at=_now() + SESSION_TTL))
    return token


def staff_for_token(db: Session, token: str) -> StaffUser | None:
    sess = db.scalars(
        select(StaffSession).where(
            StaffSession.token_hash == sha256(token),
            StaffSession.revoked_at.is_(None),
            StaffSession.expires_at > _now(),
        )
    ).first()
    if not sess:
        return None
    user = db.get(StaffUser, sess.staff_user_id)
    return user if user and user.active else None


def issue_password_setup(user: StaffUser, days: int = 7) -> str:
    token = secrets.token_urlsafe(32)
    user.password_setup_token_hash = sha256(token)
    user.password_setup_expires_at = _now() + timedelta(days=days)
    return token


def set_password_with_token(db: Session, token: str, password: str) -> StaffUser:
    user = db.scalars(select(StaffUser).where(StaffUser.password_setup_token_hash == sha256(token))).first()
    if not user or not user.password_setup_expires_at or user.password_setup_expires_at < _now():
        raise AppError("FORBIDDEN", "This link has expired. Ask the organizers for a new one.", 401)
    user.password_hash = hash_password(password)
    user.password_setup_token_hash = None
    user.password_setup_expires_at = None
    return user
