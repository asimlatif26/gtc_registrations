"""Focal person dashboard API (`/focal/*`). Always scoped to the signed-in focal person's institute (rule 3)."""

import uuid
from collections.abc import Callable
from contextlib import AbstractContextManager

from fastapi import APIRouter, BackgroundTasks, Depends
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import client_ip, require_focal
from app.errors import AppError
from app.models import RegistrationStatus, StaffUser
from app.schemas.institutes import InstituteProfileIn, SeatRequestIn
from app.services import (
    admin_registrations,
    card_downloads,
    cards,
    exports,
    handover,
    institute_apply,
    print_jobs,
    seat_requests,
    storage,
)
from app.services import focal as svc

router = APIRouter(prefix="/focal", tags=["focal person"])


class ReasonIn(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class BulkIn(BaseModel):
    ids: list[uuid.UUID] = Field(min_length=1, max_length=500)


@router.get("/overview")
def overview(db: Session = Depends(get_db), user: StaffUser = Depends(require_focal)):
    out = svc.overview(db, user)
    db.commit()  # may have created the focal person's own registration
    return out


@router.post("/join-code/rotate")
def rotate(db: Session = Depends(get_db), user: StaffUser = Depends(require_focal), ip=Depends(client_ip)):
    ei = svc.my_event_institute(db, user)
    ei = institute_apply.rotate_join_code(db, ei.id, user, ip)
    db.commit()
    return {"join_code": ei.join_code, "join_link": institute_apply.join_link(ei.join_code)}


@router.get("/registrations")
def registrations(
    status: RegistrationStatus | None = None, db: Session = Depends(get_db), user: StaffUser = Depends(require_focal)
):
    return svc.list_registrations(db, user, status)


@router.get("/registrations/{reg_id}")
def detail(reg_id: uuid.UUID, db: Session = Depends(get_db), user=Depends(require_focal), ip=Depends(client_ip)):
    out = svc.detail(db, user, reg_id, ip)
    db.commit()  # audit row
    return out


@router.get("/registrations/{reg_id}/student-card")
def student_card(reg_id: uuid.UUID, db: Session = Depends(get_db), user=Depends(require_focal), ip=Depends(client_ip)):
    data, mime = svc.student_card_image(db, user, reg_id, ip)
    db.commit()
    return Response(data, media_type=mime, headers={"Cache-Control": "private, no-store"})


@router.get("/registrations/{reg_id}/photo.jpg")
def photo(
    reg_id: uuid.UUID,
    thumb: bool = False,
    db: Session = Depends(get_db),
    user=Depends(require_focal),
    ip=Depends(client_ip),
):
    data = svc.photo_image(db, user, reg_id, thumb, ip)
    db.commit()
    return Response(data, media_type="image/jpeg", headers={"Cache-Control": "private, no-store"})


@router.post("/registrations/{reg_id}/approve")
def approve(reg_id: uuid.UUID, db: Session = Depends(get_db), user=Depends(require_focal)):
    reg = svc.approve(db, user, reg_id)
    db.commit()
    return {"id": reg.id, "status": reg.status, "attendee_code": reg.attendee_code}


@router.post("/registrations/bulk-approve")
def bulk_approve(body: BulkIn, db: Session = Depends(get_db), user=Depends(require_focal)):
    out = svc.bulk_approve(db, user, body.ids)
    db.commit()
    return out


@router.post("/registrations/{reg_id}/reject")
def reject(reg_id: uuid.UUID, body: ReasonIn, db: Session = Depends(get_db), user=Depends(require_focal)):
    reg = svc.reject(db, user, reg_id, body.reason)
    db.commit()
    return {"id": reg.id, "status": reg.status}


@router.post("/registrations/{reg_id}/request-changes")
def request_changes(reg_id: uuid.UUID, body: ReasonIn, db: Session = Depends(get_db), user=Depends(require_focal)):
    reg = svc.request_changes(db, user, reg_id, body.reason)
    db.commit()
    return {"id": reg.id, "status": reg.status}


@router.post("/registrations/{reg_id}/waitlist")
def waitlist(reg_id: uuid.UUID, db: Session = Depends(get_db), user=Depends(require_focal)):
    reg = svc.waitlist(db, user, reg_id)
    db.commit()
    return {"id": reg.id, "status": reg.status}


@router.post("/registrations/{reg_id}/revoke")
def revoke(reg_id: uuid.UUID, body: ReasonIn, db: Session = Depends(get_db), user=Depends(require_focal)):
    reg = svc.revoke(db, user, reg_id, body.reason)
    db.commit()
    return {"id": reg.id, "status": reg.status}


@router.get("/institute")
def get_profile(db: Session = Depends(get_db), user: StaffUser = Depends(require_focal)):
    return svc.profile(db, user)


@router.patch("/institute")
def patch_profile(
    body: InstituteProfileIn, db: Session = Depends(get_db), user=Depends(require_focal), ip=Depends(client_ip)
):
    out = svc.update_profile(db, user, body.lost_found_address, body.lost_found_phone, body.email_domains, ip)
    db.commit()
    return out


@router.get("/poster-qr.svg")
def poster_qr(db: Session = Depends(get_db), user: StaffUser = Depends(require_focal)):
    return Response(svc.poster_qr_svg(db, user), media_type="image/svg+xml", headers={"Cache-Control": "no-store"})


@router.get("/seat-requests")
def my_seat_requests(db: Session = Depends(get_db), user: StaffUser = Depends(require_focal)):
    return seat_requests.mine(db, user)


@router.post("/seat-requests", status_code=201)
def create_seat_request(
    body: SeatRequestIn, db: Session = Depends(get_db), user=Depends(require_focal), ip=Depends(client_ip)
):
    out = seat_requests.create(db, user, body.extra, body.reason, ip)
    db.commit()
    return out


# --- Cards and printing --------------------------------------------------------------------------------------------
class PrintJobIn(BaseModel):
    layout: str
    selection: str = "new"
    ids: list[uuid.UUID] | None = Field(default=None, max_length=2000)
    sort: str = "name"
    gutter_mm: int = 0


def job_session_factory() -> Callable[[], AbstractContextManager[Session]]:
    """Background jobs need their own session (the request's is closed by then). Overridden in tests."""
    from app.db import SessionLocal

    return SessionLocal


@router.get("/cards/status")
def card_status(db: Session = Depends(get_db), user: StaffUser = Depends(require_focal)):
    return print_jobs.card_status(db, user)


@router.get("/registrations/{reg_id}/card/{side}.png")
def card_png(reg_id: uuid.UUID, side: str, db: Session = Depends(get_db), user=Depends(require_focal)):
    if side not in ("front", "back"):
        raise AppError("NOT_FOUND", "No such side.", 404)
    ei = svc.my_event_institute(db, user)
    reg = svc.my_registration(db, ei, reg_id)
    r = cards.pngs(db, cards.ensure(db, reg))
    db.commit()
    return Response(
        r.front if side == "front" else r.back, media_type="image/png", headers={"Cache-Control": "private, no-store"}
    )


def _file_response(data: bytes, mime: str, name: str) -> Response:
    return Response(
        data,
        media_type=mime,
        headers={"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "private, no-store"},
    )


@router.get("/registrations/{reg_id}/card/{side}.jpg")
def card_jpeg(
    reg_id: uuid.UUID, side: str, db: Session = Depends(get_db), user=Depends(require_focal), ip=Depends(client_ip)
):
    reg = svc.my_registration(db, svc.my_event_institute(db, user), reg_id)
    out = card_downloads.card_file(db, user, reg, side, ip)
    db.commit()
    return _file_response(*out)


@router.get("/registrations/{reg_id}/card.zip")
def card_zip(reg_id: uuid.UUID, db: Session = Depends(get_db), user=Depends(require_focal), ip=Depends(client_ip)):
    reg = svc.my_registration(db, svc.my_event_institute(db, user), reg_id)
    out = card_downloads.card_file(db, user, reg, "zip", ip)
    db.commit()
    return _file_response(*out)


@router.post("/print-jobs", status_code=202)
def create_print_job(
    body: PrintJobIn,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
    user: StaffUser = Depends(require_focal),
    factory=Depends(job_session_factory),
    ip=Depends(client_ip),
):
    job = print_jobs.create(db, user, body.layout, body.selection, body.ids, body.sort, body.gutter_mm, ip)
    db.commit()
    background.add_task(print_jobs.run, factory, job.id)
    return print_jobs.to_out(job)


@router.get("/print-jobs")
def list_print_jobs(db: Session = Depends(get_db), user: StaffUser = Depends(require_focal)):
    return print_jobs.mine(db, user)


@router.get("/print-jobs/{job_id}")
def get_print_job(job_id: uuid.UUID, db: Session = Depends(get_db), user: StaffUser = Depends(require_focal)):
    return print_jobs.to_out(print_jobs.get_mine(db, user, job_id))


@router.get("/print-jobs/{job_id}/file")
def print_job_file(job_id: uuid.UUID, db: Session = Depends(get_db), user: StaffUser = Depends(require_focal)):
    job = print_jobs.get_mine(db, user, job_id)
    if job.status != "done" or not job.file_key:
        raise AppError("NOT_FOUND", "The file is not ready.", 404)
    mime = "application/zip" if job.file_name.endswith(".zip") else "application/pdf"
    return Response(
        storage.get(job.file_key),
        media_type=mime,
        headers={
            "Content-Disposition": f'attachment; filename="{job.file_name}"',
            "Cache-Control": "private, no-store",
        },
    )


# --- Hand-over (G5) and re-issue requests ---------------------------------------------------------------------------
class HandoverIn(BaseModel):
    ids: list[uuid.UUID] | None = Field(default=None, max_length=500)
    token: str | None = Field(default=None, max_length=400)


@router.post("/handovers")
def record_handover(body: HandoverIn, db: Session = Depends(get_db), user: StaffUser = Depends(require_focal)):
    if body.token:
        out = handover.scan(db, user, body.token)
    elif body.ids:
        out = handover.tick(db, user, body.ids)
    else:
        raise AppError("VALIDATION", "Choose students or scan a card.", 422)
    db.commit()
    return out


@router.get("/handovers/pending")
def handovers_pending(db: Session = Depends(get_db), user: StaffUser = Depends(require_focal)):
    return handover.pending(db, user)


@router.post("/handovers/{reg_id}/undo", status_code=204)
def handover_undo(reg_id: uuid.UUID, db: Session = Depends(get_db), user: StaffUser = Depends(require_focal)):
    handover.undo(db, user, reg_id)
    db.commit()


@router.post("/registrations/{reg_id}/reissue-request", status_code=204)
def reissue_request(
    reg_id: uuid.UUID, body: ReasonIn, db: Session = Depends(get_db), user=Depends(require_focal), ip=Depends(client_ip)
):
    admin_registrations.request_reissue(db, user, reg_id, body.reason, ip)
    db.commit()


@router.get("/exports/students.xlsx")
def students_export(db: Session = Depends(get_db), user: StaffUser = Depends(require_focal), ip=Depends(client_ip)):
    data, name = exports.focal_students(db, user, ip)
    db.commit()
    return Response(
        data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "private, no-store"},
    )
