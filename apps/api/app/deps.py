from fastapi import Depends, Header, Request
from sqlalchemy.orm import Session

from app.db import get_db
from app.errors import AppError
from app.models import StaffRole, StaffUser
from app.services import auth


def client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def applicant_email(x_application_token: str = Header(...)) -> str:
    return auth.read_app_token(x_application_token)


def current_staff(authorization: str = Header(default=""), db: Session = Depends(get_db)) -> StaffUser:
    scheme, _, token = authorization.partition(" ")
    user = auth.staff_for_token(db, token) if scheme.lower() == "bearer" and token else None
    if not user:
        raise AppError("FORBIDDEN", "Please sign in.", 401)
    return user


def require_admin(user: StaffUser = Depends(current_staff)) -> StaffUser:
    if user.role not in (StaffRole.admin, StaffRole.super_admin):
        raise AppError("FORBIDDEN", "Admins only.", 403)
    return user


def require_focal(user: StaffUser = Depends(current_staff)) -> StaffUser:
    if user.role != StaffRole.focal_person:
        raise AppError("FORBIDDEN", "Focal persons only.", 403)
    return user
