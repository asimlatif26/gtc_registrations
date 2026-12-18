"""Daily pending digest to focal persons (REQUIREMENTS.md §7). Run once a day (cron, ~09:00 PKT):
    uv run python -m app.scripts.send_pending_digest
Idempotent per institute per Pakistan day (audit_log `digest.sent`), so a second run the same day sends nothing."""

from __future__ import annotations

from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import AuditLog, Event, EventInstitute, EventInstituteStatus
from app.services import audit, notify, seats
from app.services import focal as focal_svc

PKT = ZoneInfo("Asia/Karachi")


def _start_of_pkt_day(now: datetime) -> datetime:
    local = now.astimezone(PKT)
    return datetime.combine(local.date(), time.min, tzinfo=PKT).astimezone(UTC)


def send_pending_digests(db: Session, now: datetime | None = None) -> int:
    now = now or datetime.now(UTC)
    ev = db.scalars(select(Event).where(Event.is_active)).first()
    if not ev or (ev.focal_approval_closes_at and now > ev.focal_approval_closes_at + timedelta(days=1)):
        return 0
    day_start = _start_of_pkt_day(now)
    base = get_settings().public_base_url
    sent = 0
    eis = db.scalars(
        select(EventInstitute).where(
            EventInstitute.event_id == ev.id, EventInstitute.status == EventInstituteStatus.approved
        )
    ).unique()
    for ei in eis:
        c = focal_svc.counts(db, ei.id)
        if c["submitted"] == 0:
            continue
        already = db.scalars(
            select(AuditLog.id).where(
                AuditLog.action == "digest.sent", AuditLog.entity_id == str(ei.id), AuditLog.at >= day_start
            )
        ).first()
        if already:
            continue
        used = seats.seats_used(db, ei.id)
        left = max(ei.seat_quota - used, 0)
        lines = [
            f"{c['submitted']} student(s) are waiting for your review.",
            f"Seats: {used} of {ei.seat_quota} used, {left} left. Waitlist: {c['waitlisted']}.",
        ]
        if ev.focal_approval_closes_at:
            close = ev.focal_approval_closes_at.astimezone(PKT).strftime("%d %b %Y, %H:%M")
            lines.append(f"Approvals close {close} (PKT).")
        lines.append(f"\nReview them: {base}/institute")
        notify.send_email(
            ei.focal_person.official_email,
            f"GTC 2027: {c['submitted']} student(s) waiting for review",
            "\n".join(lines),
        )
        audit.log(db, "digest.sent", "event_institute", ei.id, data={"pending": c["submitted"]})
        db.flush()  # the once-a-day check must see this within the same transaction
        sent += 1
    return sent


def send_handover_reminders(db: Session, now: datetime | None = None) -> int:
    """15 Jan reminder (REQUIREMENTS.md §7) to focal persons with approved cards not yet handed over.
    Once per institute per Pakistan day, like the digest."""
    from app.services.print_jobs import card_counts

    now = now or datetime.now(UTC)
    ev = db.scalars(select(Event).where(Event.is_active)).first()
    if not ev:
        return 0
    day_start = _start_of_pkt_day(now)
    base = get_settings().public_base_url
    sent = 0
    eis = db.scalars(
        select(EventInstitute).where(
            EventInstitute.event_id == ev.id, EventInstitute.status == EventInstituteStatus.approved
        )
    ).unique()
    for ei in eis:
        c = card_counts(db, ei.id)
        missing = c["approved"] - c["handed_over"]
        if missing <= 0:
            continue
        if db.scalars(
            select(AuditLog.id).where(
                AuditLog.action == "handover.reminder", AuditLog.entity_id == str(ei.id), AuditLog.at >= day_start
            )
        ).first():
            continue
        notify.send_email(
            ei.focal_person.official_email,
            f"GTC 2027: {missing} card(s) not handed over yet",
            f"{c['approved']} approved, {c['printed']} printed, {c['handed_over']} handed over.\n"
            "Only printed cards are accepted at the gate (19-21 January). Please print the remaining cards and record "
            f"each hand-over in your dashboard: {base}/institute/handover",
        )
        audit.log(db, "handover.reminder", "event_institute", ei.id, data={"missing": missing})
        db.flush()
        sent += 1
    return sent
