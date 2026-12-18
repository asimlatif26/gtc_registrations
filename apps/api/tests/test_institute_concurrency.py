"""Two admins approving the same application at the same moment: exactly one wins (row lock + status check)."""

import threading
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.errors import AppError
from app.models import Event, EventInstitute, IdType, Institute, InstituteType, Person, StaffRole, StaffUser
from app.models.institute import EventInstituteStatus, FocalPerson
from app.schemas.institutes import ApproveIn
from app.services import cnic, institute_apply

TABLES = "seat_request, event_institute, staff_session, focal_person, audit_log, staff_user, photo, person, institute"


@pytest.fixture
def committed(db_engine, monkeypatch):
    from app.config import get_settings

    monkeypatch.setenv("EMAIL_BACKEND", "memory")
    get_settings.cache_clear()
    with Session(db_engine) as s:
        ev = s.scalars(select(Event).where(Event.code == "GTC27")).one()
        ev.institute_applications_open_at = datetime.now(UTC) - timedelta(days=1)
        inst = Institute(
            name="Concurrency Test University",
            short_name="CTU",
            short_code="CTU",
            type=InstituteType.university,
            city="Islamabad",
            lost_found_address="Room 1",
            lost_found_phone="0511234567",
            email_domains=["ctu.edu.pk"],
        )
        person = Person(
            full_name="Test Focal", email="focal@ctu.edu.pk", id_type=IdType.cnic, **cnic.protect(IdType.cnic, "1" * 13)
        )
        admins = [
            StaffUser(username=f"admin{i}@example.com", name="A", email=f"admin{i}@example.com", role=StaffRole.admin)
            for i in range(2)
        ]
        s.add_all([inst, person, *admins])
        s.flush()
        fp = FocalPerson(
            person_id=person.id, institute_id=inst.id, designation="X", department="Y", official_email=person.email
        )
        s.add(fp)
        s.flush()
        ei = EventInstitute(
            event_id=ev.id,
            institute_id=inst.id,
            focal_person_id=fp.id,
            status=EventInstituteStatus.applied,
            applicant_email=person.email,
        )
        s.add(ei)
        s.commit()
        ids = (ei.id, [a.id for a in admins])
    yield ids
    with db_engine.begin() as c:
        c.execute(text(f"TRUNCATE {TABLES} CASCADE"))
        c.execute(text("UPDATE event SET institute_applications_open_at = '2026-12-23 19:00+00' WHERE code='GTC27'"))
    get_settings.cache_clear()


def test_double_approve_only_one_wins(db_engine, committed):
    ei_id, admin_ids = committed
    barrier = threading.Barrier(2)
    results: list[str] = []

    def worker(admin_id):
        with Session(db_engine) as s:
            admin = s.get(StaffUser, admin_id)
            barrier.wait()
            try:
                institute_apply.approve(s, ei_id, ApproveIn(colour_hex="#1F5F3A"), admin)
                s.commit()
                results.append("ok")
            except AppError as e:
                s.rollback()
                results.append(e.code)

    threads = [threading.Thread(target=worker, args=(a,)) for a in admin_ids]
    for t in threads:
        t.start()
    for t in threads:
        t.join(20)
    assert sorted(results) == ["NOT_EDITABLE", "ok"]
    with Session(db_engine) as s:
        n = s.scalar(select(func.count()).select_from(StaffUser).where(StaffUser.role == StaffRole.focal_person))
        assert n == 1
