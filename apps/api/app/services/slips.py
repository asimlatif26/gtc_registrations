"""Blank paper entry slips (DECISIONS P1, DESK_OPERATIONS.md §2). The admin generates a numbered stock; each slip has
a signed GTS1 QR and NO person until the desk binds it (phase 4). Printed 4 x A6 per A4 on coloured paper."""

from __future__ import annotations

import io
from datetime import UTC, datetime, timedelta

import segno
from PIL import Image, ImageDraw, ImageFont
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.errors import AppError
from app.models import EntrySlip, Event, StaffUser
from app.services import audit, qr
from app.services import institute_apply as inst_svc
from app.services.keyring import get_keyring
from app.services.print_layouts import A4_PX, DPI, px

MAX_PER_BATCH = 400
A6_MM = (105.0, 148.0)


def now() -> datetime:
    return datetime.now(UTC)


def serial(n: int) -> str:
    return f"S-{n:04d}"


def generate(db: Session, admin: StaffUser, count: int, ip=None) -> dict:
    if not 1 <= count <= MAX_PER_BATCH:
        raise AppError("VALIDATION", f"Make between 1 and {MAX_PER_BATCH} slips at a time.", 422, {"count": "range"})
    signer = get_keyring().signer
    if signer is None:
        raise AppError("RENDER_UNAVAILABLE", "No QR signing key is configured on this server.", 503)
    ev = inst_svc.active_event(db)
    db.execute(select(Event.id).where(Event.id == ev.id).with_for_update())  # serialise serial numbering
    last = db.scalar(select(func.max(EntrySlip.serial)).where(EntrySlip.event_id == ev.id))
    start = int(last[2:]) + 1 if last else 1
    if start + count - 1 > 9999:
        raise AppError("VALIDATION", "Slip serials are exhausted (S-9999).", 422)
    expires = datetime.combine(ev.ends_on, datetime.min.time(), tzinfo=UTC) + timedelta(days=1)
    for n in range(start, start + count):
        tid = qr.new_token_id()
        db.add(
            EntrySlip(
                event_id=ev.id,
                serial=serial(n),
                token_id=tid,
                token=qr.sign_slip(signer, token_id=tid, serial=serial(n), expires_at=expires),
                status="blank",
            )
        )
    db.flush()
    first, lastn = serial(start), serial(start + count - 1)
    audit.log(
        db, "slip.generate", "entry_slip", None, actor_staff_id=admin.id, ip=ip, data={"from": first, "to": lastn}
    )
    return {"from": first, "to": lastn, "count": count}


def summary(db: Session) -> dict:
    ev = inst_svc.active_event(db)
    rows = db.execute(
        select(EntrySlip.status, func.count()).where(EntrySlip.event_id == ev.id).group_by(EntrySlip.status)
    ).all()
    out = {"blank": 0, "bound": 0, "voided": 0} | {s: n for s, n in rows}
    rng = db.execute(
        select(func.min(EntrySlip.serial), func.max(EntrySlip.serial)).where(EntrySlip.event_id == ev.id)
    ).one()
    return out | {"first": rng[0], "last": rng[1]}


def void(db: Session, admin: StaffUser, serials: list[str] | None, all_blank: bool, reason: str, ip=None) -> int:
    ev = inst_svc.active_event(db)
    q = select(EntrySlip).where(EntrySlip.event_id == ev.id, EntrySlip.status != "voided").with_for_update()
    if all_blank:
        q = q.where(EntrySlip.status == "blank")
    elif serials:
        q = q.where(EntrySlip.serial.in_([s.strip().upper() for s in serials]))
    else:
        raise AppError("VALIDATION", "Choose slips to void.", 422)
    n = 0
    for s in db.scalars(q):
        s.status, s.voided_by, s.voided_at, s.void_reason = "voided", admin.id, now(), reason
        n += 1
    audit.log(
        db, "slip.void", "entry_slip", None, actor_staff_id=admin.id, ip=ip, data={"count": n, "all_blank": all_blank}
    )
    return n


# --- PDF -----------------------------------------------------------------------------------------------------------
def _fonts():
    def f(name, size):
        for p in (f"/usr/share/fonts/truetype/noto/{name}", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
            try:
                return ImageFont.truetype(p, px(size * 25.4 / 72))  # size in pt
            except OSError:
                continue
        return ImageFont.load_default()

    return (
        f("NotoSans-Bold.ttf", 16),
        f("NotoSans-Bold.ttf", 12),
        f("NotoSans-Regular.ttf", 10),
        f("NotoSans-Regular.ttf", 8),
    )


def _slip(s: EntrySlip) -> Image.Image:
    w, h = px(A6_MM[0]), px(A6_MM[1])
    im = Image.new("RGB", (w, h), "white")
    d = ImageDraw.Draw(im)
    big, mid, txt, small = _fonts()
    m = px(9)  # keep clear of printer margins and the cut
    d.text((w // 2, m), "GREENING THE CAPITAL 2027", fill="black", font=mid, anchor="mt")
    d.text((w // 2, m + px(7)), "TEMPORARY ENTRY SLIP", fill="black", font=big, anchor="mt")
    d.text((w // 2, m + px(16)), f"Serial: {s.serial}", fill="black", font=mid, anchor="mt")
    buf = io.BytesIO()
    segno.make(s.token, error="q", micro=False).save(buf, kind="png", scale=6, border=4)
    q = Image.open(buf).convert("RGB")
    q = q.resize((px(38), px(38)), Image.NEAREST)
    im.paste(q, ((w - q.width) // 2, m + px(23)))
    y = m + px(64)
    for label in ("Name:", "Institute:", "CNIC last 4:"):
        d.text((m, y), label, fill="black", font=txt, anchor="lm")
        x0 = m + int(d.textlength(label, font=txt)) + px(2)
        d.line([(x0, y + px(2)), (w - m, y + px(2))], fill="black", width=2)
        y += px(9)
    d.text((m, y), "Valid on:", fill="black", font=txt, anchor="lm")
    x = m + px(20)
    for day in ("19", "20", "21 Jan"):
        d.rectangle([x, y - px(2), x + px(4), y + px(2)], outline="black", width=2)
        d.text((x + px(6), y), day, fill="black", font=txt, anchor="lm")
        x += px(19)
    y += px(9)
    d.text((m, y), "Issued by:", fill="black", font=txt, anchor="lm")
    d.line([(m + px(19), y + px(2)), (w - m - px(16), y + px(2))], fill="black", width=2)
    d.text((w - m, y), "(sign)", fill="black", font=small, anchor="rm")
    d.text(
        (w // 2, h - m),
        "Not valid without CNIC. Not valid unless bound at the help desk.",
        fill="black",
        font=small,
        anchor="mb",
    )
    return im


def pdf(db: Session, first: str, last: str) -> bytes:
    ev = inst_svc.active_event(db)
    slips = db.scalars(
        select(EntrySlip)
        .where(EntrySlip.event_id == ev.id, EntrySlip.serial >= first.upper(), EntrySlip.serial <= last.upper())
        .order_by(EntrySlip.serial)
    ).all()
    if not slips:
        raise AppError("NOT_FOUND", "No slips in that range.", 404)
    if len(slips) > MAX_PER_BATCH:
        raise AppError("VALIDATION", f"Print at most {MAX_PER_BATCH} slips per file.", 422)
    pages = []
    aw, ah = px(A6_MM[0]), px(A6_MM[1])
    for i in range(0, len(slips), 4):
        page = Image.new("RGB", A4_PX, "white")
        d = ImageDraw.Draw(page)
        for j, s in enumerate(slips[i : i + 4]):
            page.paste(_slip(s), ((j % 2) * aw, (j // 2) * ah))
        # cut lines between the four A6 slips
        d.line([(aw, 0), (aw, A4_PX[1])], fill=(160, 160, 160), width=2)
        d.line([(0, ah), (A4_PX[0], ah)], fill=(160, 160, 160), width=2)
        pages.append(page)
    buf = io.BytesIO()
    pages[0].save(buf, "PDF", save_all=True, append_images=pages[1:], resolution=DPI, quality=90)
    return buf.getvalue()
