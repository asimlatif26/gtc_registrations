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
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.config import get_settings
from app.errors import AppError
from app.models import Otp, StaffSession, StaffUser
from app.services import notify

_ph = PasswordHasher()
APP_TOKEN_TTL_S = 6 * 3600
SESSION_TTL = timedelta(hours=12)
OTP_MAX_PER_DAY = 10  # per email + purpose, rolling 24 h; with 5 guesses per code this caps guessing at 50/day
MAX_FAILED_LOGINS = 5  # consecutive wrong passwords before a temporary lock
LOCKOUT_MINUTES = 15
# Verified against when the username does not exist, so unknown and known usernames take the same time.
_DUMMY_HASH = _ph.hash("dummy-password-for-timing")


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
    today = db.scalar(
        select(func.count())
        .select_from(Otp)
        .where(Otp.email == email, Otp.purpose == purpose, Otp.created_at > _now() - timedelta(hours=24))
    )
    if today >= OTP_MAX_PER_DAY:
        raise AppError("RATE_LIMITED", "Too many codes requested for this email today. Please try again tomorrow.", 429)
    code = f"{secrets.randbelow(10**6):06d}"
    db.add(
        Otp(
            email=email,
            purpose=purpose,
            code_hash=sha256(f"{email.lower()}:{code}"),
            expires_at=_now() + timedelta(minutes=s.otp_ttl_minutes),
            created_at=_now(),
        )
    )
    db.flush()  # later rate-limit counts in the same transaction must see this code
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
def make_app_token(email: str, purpose: str = "apply") -> str:
    """Purpose-scoped: an institute applicant's token ("apply") is not a student's ("registrant"), and vice versa."""
    payload = base64.urlsafe_b64encode(
        json.dumps({"e": email.lower(), "p": purpose, "x": int(time.time()) + APP_TOKEN_TTL_S}).encode()
    ).decode()
    sig = hmac.new(get_settings().app_token_secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return f"{payload}.{sig}"


def read_app_token(token: str, purpose: str = "apply") -> str:
    try:
        payload, sig = token.rsplit(".", 1)
        good = hmac.new(get_settings().app_token_secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, good):
            raise ValueError
        data = json.loads(base64.urlsafe_b64decode(payload))
        if data["x"] < time.time() or data.get("p") != purpose:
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
    if user and user.locked_until and user.locked_until > _now():
        raise AppError("LOCKED", f"Too many wrong passwords. Try again in {LOCKOUT_MINUTES} minutes.", 429)
    try:
        # Always run argon2, even for unknown users, so timing does not reveal which usernames exist.
        ok = _ph.verify(user.password_hash if user and user.password_hash else _DUMMY_HASH, password)
        ok = bool(ok and user and user.password_hash)
    except VerifyMismatchError:
        ok = False
    if not ok or (user.valid_until and user.valid_until < _now()):
        if user:
            _record_failed_login(db, user)
        raise AppError("FORBIDDEN", "Wrong username or password.", 401)
    user.failed_logins = 0
    user.locked_until = None
    token = secrets.token_urlsafe(32)
    db.add(StaffSession(staff_user_id=user.id, token_hash=sha256(token), expires_at=_now() + SESSION_TTL))
    db.flush()  # counter reset + session visible to later queries in this transaction (no autoflush)
    return token


def _record_failed_login(db: Session, user: StaffUser) -> None:
    """Atomic increment, committed now: the request ends in an error and the router will not commit."""
    count = db.execute(
        update(StaffUser)
        .where(StaffUser.id == user.id)
        .values(failed_logins=StaffUser.failed_logins + 1)
        .returning(StaffUser.failed_logins)
    ).scalar_one()
    if count >= MAX_FAILED_LOGINS:
        db.execute(
            update(StaffUser)
            .where(StaffUser.id == user.id)
            .values(failed_logins=0, locked_until=_now() + timedelta(minutes=LOCKOUT_MINUTES))
        )
    db.commit()
    db.refresh(user)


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
