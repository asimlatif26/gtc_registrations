from sqlalchemy.orm import Session

from app.models.audit import AuditLog

_FORBIDDEN_KEYS = {"id_number", "cnic", "phone", "otp", "token", "password", "photo"}


def log(
    db: Session,
    action: str,
    entity_type: str,
    entity_id,
    *,
    actor_staff_id=None,
    actor_email=None,
    data: dict | None = None,
    ip: str | None = None,
) -> None:
    data = data or {}
    bad = _FORBIDDEN_KEYS & {k.lower() for k in data}
    assert not bad, f"audit data must not contain {bad}"
    db.add(
        AuditLog(
            action=action,
            entity_type=entity_type,
            entity_id=str(entity_id) if entity_id else None,
            actor_staff_id=actor_staff_id,
            actor_email=actor_email,
            data=data,
            ip=ip,
        )
    )
