"""Issued cards (DATA_MODEL.md `card`). A card is issued the first time an approved registration needs one
(preview, print job, later the gate roster). Everything printed is frozen in `theme_snapshot` at issue time,
so later profile edits never silently change an issued card (PROJECT_RULES.md §6); a re-issue makes version + 1.
"""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import AppError
from app.models import Card, Category, Event, EventInstitute, Person, Registration
from app.models import RegistrationStatus as RS
from app.services import audit, card_render, institute_colour, qr, signing_keys, storage
from app.services.keyring import get_keyring

log = logging.getLogger(__name__)

CATEGORY_LABEL = {"ST": "STUDENT", "FP": "FOCAL PERSON"}


def now() -> datetime:
    return datetime.now(UTC)


def on_colour(hex_colour: str) -> str:
    """CARD_DESIGN.md §5: near-black band text when white fails 4.5:1 on a light institute colour."""
    c = institute_colour.contrast_with_white(institute_colour.hex_to_rgb01(hex_colour))
    return "#FFFFFF" if c >= 4.5 else "#111111"


def snapshot(db: Session, reg: Registration, version: int) -> dict:
    ei = db.get(EventInstitute, reg.event_institute_id)
    inst = ei.institute
    person = db.get(Person, reg.person_id)
    cat = db.get(Category, reg.category_id)
    from app.models import Photo

    photo = db.get(Photo, reg.photo_id) if reg.photo_id else None
    extra = reg.extra or {}
    if cat.code == "ST":
        programme = " · ".join(
            x for x in (extra.get("programme"), f"Semester {extra['semester']}" if extra.get("semester") else None) if x
        )
    else:
        programme = " · ".join(x for x in (reg.designation, reg.department) if x)
    colour = inst.colour_hex or "#1F5F3A"
    return {
        "version": version,
        "name": person.card_name or person.full_name,
        "programme": programme,
        "category": cat.code,
        "category_label": CATEGORY_LABEL.get(cat.code, cat.code),
        "attendee_code": reg.attendee_code,
        "days": reg.days,
        "photo_key": photo.processed_key if photo else None,
        "institute_name": inst.name,
        "short_name": inst.short_name,
        "short_code": inst.short_code,
        "colour_hex": colour,
        "on_colour": on_colour(colour),
        "logo_key": inst.logo_key,
        "lost_found_address": inst.lost_found_address,
        "lost_found_phone": inst.lost_found_phone,
    }


def current(db: Session, reg_id: uuid.UUID) -> Card | None:
    return db.scalars(select(Card).where(Card.registration_id == reg_id, Card.superseded_at.is_(None))).first()


def issue(db: Session, reg: Registration, actor_id: uuid.UUID | None = None) -> Card:
    """New card version for an approved registration (supersedes the current one)."""
    if reg.status != RS.approved or not reg.attendee_code:
        raise AppError("NOT_EDITABLE", "Only approved registrations get a card.", 409)
    signer = get_keyring().signer
    if signer is None:
        raise AppError("RENDER_UNAVAILABLE", "No QR signing key is configured on this server.", 503)
    old = current(db, reg.id)
    version = (old.version + 1) if old else max(reg.card_version, 1)
    if old:
        old.superseded_at = now()
        db.flush()  # partial unique index: one current card per registration
    snap = snapshot(db, reg, version)
    card_render.fit_name(snap["name"])  # fail early with "set a shorter card name"
    if snap["programme"]:
        card_render.fit_programme(snap["programme"])
    ev = db.get(Event, reg.event_id)
    issued = now()
    token_id = qr.new_token_id()
    token = qr.sign_card(
        signer,
        token_id=token_id,
        attendee_code=reg.attendee_code,
        version=version,
        category=snap["category"],
        institute=snap["short_code"],
        days=reg.days,
        issued_at=issued,
        expires_at=datetime.combine(ev.ends_on, datetime.min.time(), tzinfo=UTC) + timedelta(days=1),
    )
    card = Card(
        registration_id=reg.id,
        version=version,
        token_id=token_id,
        token=token,
        kid=signer.kid,
        issued_at=issued,
        theme_snapshot=snap,
    )
    db.add(card)
    reg.card_version = version
    db.flush()
    audit.log(db, "card.issue", "registration", reg.id, actor_staff_id=actor_id, data={"version": version})
    return card


def ensure(db: Session, reg: Registration) -> Card:
    return current(db, reg.id) or issue(db, reg)


def issue_at_approval(db: Session, reg: Registration, actor_id: uuid.UUID | None = None) -> Card | None:
    """Every approved registration gets its card (signed QR + frozen theme) straight away, so its files can be
    downloaded at any time. Images are rendered on first download. A problem (name too long for the card, no signing
    key) never blocks the approval: the card is issued later, on first preview, print or download."""
    if current(db, reg.id):
        return current(db, reg.id)
    try:
        return issue(db, reg, actor_id)
    except AppError as e:
        log.warning("card not issued at approval for %s: %s", reg.id, e.code)
    except signing_keys.KeyError_:
        log.exception("card not issued at approval for %s: signing key problem", reg.id)
    return None


def pngs(db: Session, card: Card) -> card_render.RenderedCard:
    """Rendered images, cached in storage per card version."""
    if card.front_png_key and card.back_png_key:
        return card_render.RenderedCard(storage.get(card.front_png_key), storage.get(card.back_png_key))
    r = card_render.render(card.theme_snapshot, card.token)
    card.front_png_key = storage.put("cards", r.front, "png")
    card.back_png_key = storage.put("cards", r.back, "png")
    db.flush()
    return r
