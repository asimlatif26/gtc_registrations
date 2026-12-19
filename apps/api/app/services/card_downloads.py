"""Card files as JPEG, per student, for the focal person (own institute) and admins (any institute).

A download is a way of printing (the file leaves the system to be printed somewhere), so it marks the card printed
like a print job does; the on-screen PNG preview does not. Audit-logged (rule 9)."""

from __future__ import annotations

import io
import re
import zipfile
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.errors import AppError
from app.models import Registration, StaffUser
from app.models import RegistrationStatus as RS
from app.services import audit, cards, print_layouts

SIDES = ("front", "back")


def safe_name(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "_", name).strip("_")[:40] or "card"


def card_file(db: Session, actor: StaffUser, reg: Registration, fmt: str, ip=None) -> tuple[bytes, str, str]:
    """fmt: 'front' | 'back' (one JPEG) or 'zip' (both). Returns (data, media type, file name)."""
    if fmt not in (*SIDES, "zip"):
        raise AppError("NOT_FOUND", "No such side.", 404)
    if reg.status != RS.approved:
        raise AppError("NOT_EDITABLE", "Only approved registrations have a card.", 409)
    card = cards.ensure(db, reg)
    rendered = cards.pngs(db, card)
    base = f"{card.theme_snapshot['attendee_code']}_{safe_name(card.theme_snapshot['name'])}"
    if fmt == "zip":
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:
            z.writestr(f"{base}_front.jpg", print_layouts.to_jpeg(rendered.front))
            z.writestr(f"{base}_back.jpg", print_layouts.to_jpeg(rendered.back))
        out = (buf.getvalue(), "application/zip", f"{base}.zip")
    else:
        png = rendered.front if fmt == "front" else rendered.back
        out = (print_layouts.to_jpeg(png), "image/jpeg", f"{base}_{fmt}.jpg")
    card.first_printed_at = card.first_printed_at or datetime.now(UTC)
    card.print_count += 1
    db.flush()
    audit.log(
        db, "card.download", "registration", reg.id, actor_staff_id=actor.id, ip=ip,
        data={"format": fmt, "version": card.version},
    )  # fmt: skip
    return out
