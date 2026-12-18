"""Event staff accounts (gate, desk, admins) created by an admin (SECURITY_PRIVACY.md §8: event-only accounts
expire after the event). The new person sets their own password from an emailed link."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.errors import AppError
from app.models import StaffRole, StaffSession, StaffUser
from app.services import audit, auth, notify

CREATABLE = {StaffRole.gate, StaffRole.desk, StaffRole.admin, StaffRole.viewer}


def _out(u: StaffUser) -> dict:
    return {
        "id": u.id,
        "username": u.username,
        "name": u.name,
        "role": u.role,
        "active": u.active,
        "valid_until": u.valid_until,
        "has_password": bool(u.password_hash),
    }


def list_staff(db: Session) -> list[dict]:
    users = db.scalars(
        select(StaffUser).where(StaffUser.role != StaffRole.focal_person).order_by(StaffUser.role, StaffUser.name)
    )
    return [_out(u) for u in users]


def create(
    db: Session, admin: StaffUser, username: str, name: str, role: StaffRole, valid_until: datetime | None, ip=None
) -> dict:
    if role not in CREATABLE:
        raise AppError("VALIDATION", "Choose gate, desk, admin or viewer.", 422, {"role": "invalid"})
    if role == StaffRole.admin and admin.role != StaffRole.super_admin:
        raise AppError("FORBIDDEN", "Only a super admin can create admins.", 403)
    if db.scalars(select(StaffUser).where(StaffUser.username == username)).first():
        raise AppError("VALIDATION", "That username is already used.", 409, {"username": "duplicate"})
    u = StaffUser(username=username, email=username, name=name, role=role, active=True, valid_until=valid_until)
    db.add(u)
    token = auth.issue_password_setup(u, days=7)
    db.flush()
    audit.log(db, "staff.create", "staff_user", u.id, actor_staff_id=admin.id, ip=ip, data={"role": role.value})
    base = get_settings().public_base_url
    notify.send_email(
        username,
        "GTC 2027: your staff account",
        f"An account was created for you ({role.value}).\n\nSet your password (link valid 7 days): "
        f"{base}/staff/set-password#{token}\nUsername: {username}",
    )
    return _out(u)


def deactivate(db: Session, admin: StaffUser, user_id: uuid.UUID, ip=None) -> dict:
    u = db.get(StaffUser, user_id)
    if not u or u.role == StaffRole.focal_person:
        raise AppError("NOT_FOUND", "Staff account not found.", 404)
    if u.id == admin.id:
        raise AppError("VALIDATION", "You can't deactivate your own account.", 409)
    # Same hierarchy as create(): only a super admin can act on admin-level accounts.
    if u.role in (StaffRole.admin, StaffRole.super_admin) and admin.role != StaffRole.super_admin:
        raise AppError("FORBIDDEN", "Only a super admin can deactivate admins.", 403)
    if u.role == StaffRole.super_admin:
        others = db.scalars(
            select(StaffUser.id).where(StaffUser.role == StaffRole.super_admin, StaffUser.active, StaffUser.id != u.id)
        ).first()
        if not others:
            raise AppError("VALIDATION", "This is the last active super admin.", 409)
    u.active = False
    for s in db.scalars(
        select(StaffSession).where(StaffSession.staff_user_id == u.id, StaffSession.revoked_at.is_(None))
    ):
        s.revoked_at = datetime.now(UTC)  # signed-in devices lose access immediately
    audit.log(db, "staff.deactivate", "staff_user", u.id, actor_staff_id=admin.id, ip=ip)
    return _out(u)
