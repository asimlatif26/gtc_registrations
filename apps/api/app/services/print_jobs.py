"""Print jobs (CARD_DESIGN.md §7.4, INSTITUTES_AND_FOCAL_PERSONS.md §7): pick cards, render, compose the file,
log the job and mark cards printed. `create` runs in the request; `run` runs afterwards in the background with
its own session (FastAPI BackgroundTasks now; an RQ worker later can call the same function)."""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import AppError
from app.models import Card, EventInstitute, Person, PrintJob, Registration, StaffUser
from app.models import RegistrationStatus as RS
from app.services import audit, cards, print_layouts, storage
from app.services import focal as focal_svc

log = logging.getLogger(__name__)

LAYOUTS = {
    "a4_9up_duplex": ("pdf", "A4 sheets, double-sided"),
    "a4_9up_fronts": ("pdf", "A4 sheets, fronts only"),
    "a4_9up_backs": ("pdf", "A4 sheets, backs only"),
    "alignment": ("pdf", "Alignment test page"),
    "cr80_single": ("pdf", "Single cards (PVC printer)"),
    "png_zip": ("zip", "PNG images (ZIP)"),
    "jpeg_zip": ("zip", "JPEG images (ZIP)"),
}
SELECTIONS = ("new", "all", "selected", "reissued")
SORTS = ("name", "department")


def now() -> datetime:
    return datetime.now(UTC)


def _approved(db: Session, ei_id: uuid.UUID) -> list[Registration]:
    return list(
        db.scalars(
            select(Registration).where(Registration.event_institute_id == ei_id, Registration.status == RS.approved)
        )
    )


def _sort_key(db: Session, sort: str):
    def key(reg: Registration):
        name = db.get(Person, reg.person_id).full_name.lower()
        return ((reg.department or "").lower(), name) if sort == "department" else (name,)

    return key


def create(
    db: Session,
    user: StaffUser,
    layout: str,
    selection: str,
    ids: list[uuid.UUID] | None,
    sort: str,
    gutter_mm: int,
    ip=None,
) -> PrintJob:
    if layout not in LAYOUTS or selection not in SELECTIONS or sort not in SORTS or gutter_mm not in (0, 3):
        raise AppError("VALIDATION", "Unknown print option.", 422)
    ei = focal_svc.my_event_institute(db, user)
    card_ids: list[uuid.UUID] = []
    if layout != "alignment":
        regs = _approved(db, ei.id)
        if selection == "selected":
            wanted = set(ids or [])
            regs = [r for r in regs if r.id in wanted]
        regs.sort(key=_sort_key(db, sort))
        for reg in regs:
            card = cards.ensure(db, reg)  # issues the card (token + frozen theme) on first need
            if selection == "new" and card.first_printed_at:
                continue
            if selection == "reissued" and (card.version < 2 or card.first_printed_at):
                continue
            card_ids.append(card.id)
        if not card_ids:
            raise AppError("VALIDATION", "No cards match this selection.", 422, {"selection": "empty"})
    job = PrintJob(
        event_id=ei.event_id,
        event_institute_id=ei.id,
        created_by=user.id,
        layout=layout,
        selection=selection,
        sort=sort,
        gutter_mm=gutter_mm,
        card_ids=card_ids,
        status="queued",
    )
    db.add(job)
    db.flush()
    audit.log(
        db, "print_job.create", "print_job", job.id, actor_staff_id=user.id, ip=ip,
        data={"layout": layout, "selection": selection, "cards": len(card_ids)},
    )  # fmt: skip
    return job


def run(session_factory: Callable[[], AbstractContextManager[Session]], job_id: uuid.UUID) -> None:
    with session_factory() as db:
        job = db.get(PrintJob, job_id)
        job.status = "running"
        db.commit()
        try:
            data, ext = _build(db, job)
            short = db.get(EventInstitute, job.event_institute_id).institute.short_code
            job.file_name = f"GTC27_{short}_{job.layout}_{len(job.card_ids)}cards.{ext}"
            job.file_key = storage.put("print-jobs", data, ext)
            t = now()
            for cid in job.card_ids:
                c = db.get(Card, cid)
                c.first_printed_at = c.first_printed_at or t
                c.print_count += 1
            job.status, job.finished_at = "done", t
            db.commit()
        except Exception as e:  # noqa: BLE001 - every failure must end the job visibly
            db.rollback()
            job = db.get(PrintJob, job_id)
            job.status, job.finished_at = "failed", now()
            job.error = e.message if isinstance(e, AppError) else "The file could not be made. Please try again."
            if not isinstance(e, AppError):
                log.exception("print job %s failed", job_id)
            db.commit()


def _build(db: Session, job: PrintJob) -> tuple[bytes, str]:
    if job.layout == "alignment":
        return print_layouts.alignment_test(job.gutter_mm), "pdf"
    rendered = []
    for cid in job.card_ids:
        card = db.get(Card, cid)
        r = cards.pngs(db, card)
        rendered.append((card.theme_snapshot["attendee_code"], r.front, r.back))
    fronts, backs = [r[1] for r in rendered], [r[2] for r in rendered]
    if job.layout == "png_zip":
        return print_layouts.png_zip(rendered), "zip"
    if job.layout == "jpeg_zip":
        return print_layouts.jpeg_zip(rendered), "zip"
    if job.layout == "cr80_single":
        return print_layouts.cr80_single(fronts, backs), "pdf"
    mode = job.layout.removeprefix("a4_9up_")
    return print_layouts.a4_9up(fronts, backs, mode, job.gutter_mm), "pdf"


def to_out(job: PrintJob) -> dict:
    return {
        "id": job.id,
        "layout": job.layout,
        "layout_label": LAYOUTS[job.layout][1],
        "selection": job.selection,
        "cards": len(job.card_ids),
        "status": job.status,
        "error": job.error,
        "file_name": job.file_name,
        "created_at": job.created_at,
        "finished_at": job.finished_at,
    }


def mine(db: Session, user: StaffUser) -> list[dict]:
    ei = focal_svc.my_event_institute(db, user)
    jobs = db.scalars(
        select(PrintJob).where(PrintJob.event_institute_id == ei.id).order_by(PrintJob.created_at.desc()).limit(50)
    )
    return [to_out(j) for j in jobs]


def get_mine(db: Session, user: StaffUser, job_id: uuid.UUID) -> PrintJob:
    ei = focal_svc.my_event_institute(db, user)
    job = db.get(PrintJob, job_id)
    if not job or job.event_institute_id != ei.id:
        raise AppError("NOT_FOUND", "Print job not found.", 404)
    return job


def card_counts(db: Session, ei_id: uuid.UUID) -> dict:
    """Approved / printed / handed-over counts (§5.1, admin hand-over report)."""
    regs = _approved(db, ei_id)
    printed = 0
    for r in regs:
        c = cards.current(db, r.id)
        printed += bool(c and c.first_printed_at)
    return {"approved": len(regs), "printed": printed, "handed_over": sum(1 for r in regs if r.handed_over_at)}


def card_status(db: Session, user: StaffUser) -> dict:
    return card_counts(db, focal_svc.my_event_institute(db, user).id)
