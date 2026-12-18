"""Excel exports (SECURITY_PRIVACY.md §4).

- Security export: the ONLY place full ID numbers leave the system (rule 8). Super admin only, audit-logged,
  password-protected .xlsx; the password is shown once and never stored; the file is deleted after one download.
- Focal person's own students: no ID numbers, own institute only.
"""

from __future__ import annotations

import io
import logging
import secrets
import uuid
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from msoffcrypto.format.ooxml import OOXMLFile
from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import AppError
from app.models import Category, EventInstitute, Person, Registration, StaffRole, StaffUser
from app.models import RegistrationStatus as RS
from app.services import audit, cards, cnic, storage
from app.services import focal as focal_svc
from app.services import institute_apply as inst_svc

PKT = ZoneInfo("Asia/Karachi")
PW_ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZabcdefghjkmnpqrstuvwxyz"
SECURITY_COLUMNS = [
    "S.No", "Attendee Code", "Full Name", "CNIC/B-Form/Passport No.", "Nationality", "Gender", "Category",
    "Institute / Organization", "Department", "Programme / Designation", "Enrollment / Registration No.",
    "Contact Number", "Email", "City", "Days Attending", "Focal Person", "Focal Person Phone",
    "Registration Source", "Approved On",
]  # fmt: skip
DAY_NAMES = ("19 Jan", "20 Jan", "21 Jan")


def _days(mask: int) -> str:
    return ", ".join(d for i, d in enumerate(DAY_NAMES) if mask & (1 << i))


def _pkt(t: datetime | None) -> str:
    return t.astimezone(PKT).strftime("%d %b %Y %H:%M") if t else ""


def _sheet(wb: Workbook, title: str, header: list[str], rows: list[list], first: bool = False):
    ws = wb.active if first else wb.create_sheet()
    ws.title = title
    ws.append(header)
    for c in ws[1]:
        c.font = Font(bold=True)
    for r in rows:
        ws.append(r)
        # Formula injection: openpyxl stores text starting with "=" as a formula. Attendees type their own names,
        # departments and programmes, so force every text cell to a plain string (Excel never evaluates those).
        for cell in ws[ws.max_row]:
            if isinstance(cell.value, str):
                cell.data_type = "s"
    ws.freeze_panes = "A2"
    for i, h in enumerate(header, 1):
        width = max([len(str(h))] + [len(str(r[i - 1] or "")) for r in rows[:500]])
        ws.column_dimensions[get_column_letter(i)].width = min(max(width + 2, 8), 45)
        # IDs, phones and codes as text so Excel never turns them into numbers (lost leading zeros, 1.2E+12)
        for cell in ws.iter_rows(min_row=2, min_col=i, max_col=i):
            cell[0].number_format = "@"
    return ws


def _bytes(wb: Workbook) -> bytes:
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _approved(db: Session, ev_id, ei_id=None) -> list[Registration]:
    q = select(Registration).where(Registration.event_id == ev_id, Registration.status == RS.approved)
    if ei_id:
        q = q.where(Registration.event_institute_id == ei_id)
    return list(db.scalars(q.order_by(Registration.attendee_code)))


def security_export(db: Session, admin: StaffUser, ip=None) -> dict:
    if admin.role != StaffRole.super_admin:
        raise AppError("FORBIDDEN", "Only a super admin can export the security list.", 403)
    ev = inst_svc.active_event(db)
    rows, per_inst = [], {}
    for n, reg in enumerate(_approved(db, ev.id), 1):
        p = db.get(Person, reg.person_id)
        ei = db.get(EventInstitute, reg.event_institute_id)
        fp = db.get(Person, ei.focal_person.person_id)
        cat = db.get(Category, reg.category_id).code
        extra = reg.extra or {}
        rows.append([
            n, reg.attendee_code, p.full_name, cnic.decrypt(p.id_number_enc), p.nationality or "", p.gender or "",
            {"ST": "Student", "FP": "Focal Person"}.get(cat, cat), ei.institute.name, reg.department or "",
            extra.get("programme") or reg.designation or "", reg.enrollment_no or "", p.phone_e164 or "", p.email,
            p.city or "", _days(reg.days), fp.full_name, fp.phone_e164 or "", reg.source.value, _pkt(reg.reviewed_at),
        ])  # fmt: skip
        per_inst.setdefault(ei.id, [ei, 0])[1] += 1
    wb = Workbook()
    _sheet(wb, "Attendees", SECURITY_COLUMNS, rows, first=True)
    inst_rows = []
    for ei, count in sorted(per_inst.values(), key=lambda x: x[0].institute.name):
        fp = db.get(Person, ei.focal_person.person_id)
        inst_rows.append([ei.institute.name, fp.full_name, fp.phone_e164 or "", ei.seat_quota, count])
    _sheet(wb, "Institutes", ["Institute", "Focal Person", "Phone", "Seats", "Approved"], inst_rows)
    password = "-".join("".join(secrets.choice(PW_ALPHABET) for _ in range(4)) for _ in range(4))
    out = io.BytesIO()
    OOXMLFile(io.BytesIO(_bytes(wb))).encrypt(password, out)
    export_id = uuid.uuid4().hex
    key = storage.put(f"exports/security-{export_id}", out.getvalue(), "xlsx")
    audit.log(
        db, "export.security_xlsx", "export", export_id, actor_staff_id=admin.id, ip=ip,
        data={"rows": len(rows), "file_key": key},
    )  # fmt: skip
    stamp = datetime.now(UTC).astimezone(PKT).strftime("%Y%m%d-%H%M")
    return {
        "id": export_id,
        "file_key": key,
        "password": password,
        "rows": len(rows),
        "file_name": f"GTC27_security_{stamp}.xlsx",
    }


def take_security_file(db: Session, admin: StaffUser, export_id: str, ip=None) -> bytes:
    """One download only: the stored file is deleted afterwards."""
    if admin.role != StaffRole.super_admin:
        raise AppError("FORBIDDEN", "Only a super admin can download the security list.", 403)
    from app.models import AuditLog

    log = db.scalars(
        select(AuditLog).where(AuditLog.action == "export.security_xlsx", AuditLog.entity_id == export_id)
    ).first()
    downloaded = db.scalars(
        select(AuditLog).where(AuditLog.action == "export.security_download", AuditLog.entity_id == export_id)
    ).first()
    if not log or downloaded:
        raise AppError("NOT_FOUND", "This export was already downloaded or does not exist. Make a new one.", 404)
    data = storage.get(log.data["file_key"])
    try:
        storage.delete(log.data["file_key"])
    except Exception:  # noqa: BLE001 - the download marker below still blocks a second download
        logging.getLogger(__name__).warning(
            "security export %s downloaded but its file could not be deleted", export_id
        )
    audit.log(db, "export.security_download", "export", export_id, actor_staff_id=admin.id, ip=ip)
    return data


STUDENT_COLUMNS = [
    "S.No", "Attendee Code", "Full Name", "Email", "Mobile", "Enrollment No.", "Department", "Programme", "Semester",
    "Days", "Card", "Printed", "Handed Over",
]  # fmt: skip


def focal_students(db: Session, user: StaffUser, ip=None) -> tuple[bytes, str]:
    """Own approved students, no ID numbers (SECURITY_PRIVACY.md §4)."""
    ei = focal_svc.my_event_institute(db, user)
    rows = []
    for n, reg in enumerate(_approved(db, ei.event_id, ei.id), 1):
        p = db.get(Person, reg.person_id)
        card = cards.current(db, reg.id)
        extra = reg.extra or {}
        rows.append([
            n, reg.attendee_code, p.full_name, p.email, p.phone_e164 or "", reg.enrollment_no or "",
            reg.department or "", extra.get("programme") or reg.designation or "", extra.get("semester") or "",
            _days(reg.days),
            f"v{card.version}" if card else "", "yes" if card and card.first_printed_at else "no",
            _pkt(reg.handed_over_at) or "no",
        ])  # fmt: skip
    wb = Workbook()
    _sheet(wb, "Students", STUDENT_COLUMNS, rows, first=True)
    audit.log(
        db, "export.focal_students", "event_institute", ei.id, actor_staff_id=user.id, ip=ip, data={"rows": len(rows)}
    )
    return _bytes(wb), f"GTC27_{ei.institute.short_code}_students.xlsx"
