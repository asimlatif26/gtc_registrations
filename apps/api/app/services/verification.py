"""Card and slip verification against the database (QR_SPEC.md §4, §4a). One implementation for the public verify
page (steps 1-7, no personal data), the web /gate backup, the desk and the gate app's online check.

Result codes: valid, not_today, replaced, revoked, inactive, invalid (not ours / forged / unknown issuer / not
found), expired, slip_unbound, slip_voided. Colours: GREEN valid; AMBER not_today, slip_not_synced (app only);
RED everything else.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import (
    Card,
    Category,
    EntrySlip,
    Event,
    EventInstitute,
    EventInstituteStatus,
    InstituteStatus,
    Registration,
)
from app.models import RegistrationStatus as RS
from app.services import codes, qr
from app.services.keyring import get_keyring

PKT = ZoneInfo("Asia/Karachi")
GREEN, AMBER, RED = "green", "amber", "red"
COLOUR = {
    "valid": GREEN,
    "not_today": AMBER,
    "replaced": RED,
    "revoked": RED,
    "inactive": RED,
    "invalid": RED,
    "expired": RED,
    "slip_unbound": RED,
    "slip_voided": RED,
}
MESSAGE = {
    "valid": "Valid",
    "not_today": "Not registered for today",
    "replaced": "Replaced card: old version",
    "revoked": "Card revoked",
    "inactive": "Institute not active",
    "invalid": "Not a valid conference card",
    "expired": "Expired",
    "slip_unbound": "Slip not issued to anyone",
    "slip_voided": "Slip voided",
}


@dataclass
class Result:
    result: str
    credential: str | None = None  # card | slip
    registration: Registration | None = None
    card: Card | None = None
    slip: EntrySlip | None = None
    event_institute: EventInstitute | None = None
    notes: list[str] = field(default_factory=list)

    @property
    def colour(self) -> str:
        return COLOUR[self.result]

    @property
    def message(self) -> str:
        return MESSAGE[self.result]


def event_day_index(ev: Event, today: date) -> int | None:
    """0 for 19 Jan ... 2 for 21 Jan, None outside the event."""
    i = (today - ev.starts_on).days
    return i if 0 <= i <= (ev.ends_on - ev.starts_on).days else None


def today_pkt(now: datetime | None = None) -> date:
    s = get_settings()
    if s.gate_today_override and not s.is_production:
        return s.gate_today_override  # local demos before the event (config.py)
    return (now or datetime.now(UTC)).astimezone(PKT).date()


def _registration_checks(db: Session, reg: Registration, days_mask: int, res: Result, check_day: bool, now) -> Result:
    """Steps 5, 7, 8 shared by cards and bound slips."""
    ei = db.get(EventInstitute, reg.event_institute_id)
    res.registration, res.event_institute = reg, ei
    if reg.status != RS.approved:
        res.result = "revoked"
        return res
    if ei.status == EventInstituteStatus.suspended or ei.institute.status == InstituteStatus.suspended:
        res.result = "inactive"
        return res
    if check_day:
        ev = db.get(Event, reg.event_id)
        i = event_day_index(ev, today_pkt(now))
        if i is None or not days_mask & (1 << i):
            res.result = "not_today"
            return res
    res.result = "valid"
    return res


def verify_token(db: Session, token: str, *, check_day: bool, now: datetime | None = None) -> Result:
    v = qr.verify((token or "").strip(), get_keyring(), now=now)
    if v.verdict == qr.Verdict.EXPIRED:
        return Result("expired")
    if v.verdict != qr.Verdict.OK:
        return Result("invalid")
    if v.tag == qr.SLIP_TAG:
        return _verify_slip(db, v.payload, check_day, now)
    card = db.scalars(select(Card).where(Card.token_id == v.payload["t"])).first()
    if not card:
        return Result("invalid", "card")
    res = Result("valid", "card", card=card)
    reg = db.get(Registration, card.registration_id)
    if card.superseded_at is not None:  # step 6: a newer version exists
        res.result, res.registration = "replaced", reg
        res.event_institute = db.get(EventInstitute, reg.event_institute_id)
        return res
    return _registration_checks(db, reg, card.theme_snapshot.get("days", reg.days), res, check_day, now)


def _verify_slip(db: Session, payload: dict, check_day: bool, now) -> Result:
    slip = db.scalars(select(EntrySlip).where(EntrySlip.token_id == payload["t"])).first()
    res = Result("invalid", "slip", slip=slip)
    if not slip:
        return res
    if slip.status == "voided":
        res.result = "slip_voided"
        return res
    if slip.status != "bound" or not slip.registration_id:
        res.result = "slip_unbound"
        return res
    reg = db.get(Registration, slip.registration_id)
    return _registration_checks(db, reg, slip.valid_days or 0, res, check_day, now)


def verify_code(db: Session, code: str, *, check_day: bool, now: datetime | None = None) -> Result:
    """Typed attendee code: check character first (no DB hit for typos), then the current card."""
    code = code.strip().upper()
    if not codes.attendee_code_valid(code):
        return Result("invalid")
    reg = db.scalars(select(Registration).where(Registration.attendee_code == code)).first()
    if not reg:
        return Result("invalid")
    card = db.scalars(select(Card).where(Card.registration_id == reg.id, Card.superseded_at.is_(None))).first()
    res = Result("valid", "card", card=card)
    return _registration_checks(db, reg, reg.days, res, check_day, now)


# --- Public view (PUBLIC_VERIFY.md §3): never name, photo, ID, phone, email, programme, history -------------------
# The public page ignores today's date (steps 1-7 only) and doesn't tell revoked from expired/voided apart.
PUBLIC_RESULT = {
    "valid": "valid",
    "not_today": "valid",
    "replaced": "replaced",
    "invalid": "invalid",
    "revoked": "not_valid",
    "inactive": "not_valid",
    "expired": "not_valid",
    "slip_unbound": "not_valid",
    "slip_voided": "not_valid",
}


def public_view(db: Session, res: Result) -> dict:
    ev = db.scalars(select(Event).where(Event.is_active)).first()
    out = {
        "result": PUBLIC_RESULT[res.result],
        "event": ev.name if ev else None,
        "institute": None,
        "category": None,
        "days": None,
    }
    if out["result"] == "valid" and res.registration:
        inst = res.event_institute.institute
        cat = db.get(Category, res.registration.category_id).code
        out["institute"] = {
            "name": inst.name,
            "short_name": inst.short_name,
            "colour_hex": inst.colour_hex,
            "logo_url": f"/public/institutes/{inst.short_code}/logo.png" if inst.logo_key else None,
        }
        out["category"] = {"ST": "Student", "FP": "Focal Person"}.get(cat, cat)
        mask = res.slip.valid_days if res.credential == "slip" and res.slip else res.registration.days
        out["days"] = [d for i, d in enumerate(("19 Jan", "20 Jan", "21 Jan")) if (mask or 0) & (1 << i)]
        out["credential"] = res.credential
    return out
