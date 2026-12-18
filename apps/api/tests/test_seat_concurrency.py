"""Rule 4 / PLAN.md risk "Seat over-allocation": two focal sessions approve the LAST seat at the same moment
(different students) -> exactly one succeeds. Uses committed data and two real connections, not the rolled-back
test transaction, because the row lock is what is being tested."""

import threading

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.errors import AppError
from app.models import Category, IdType, Person, Registration, StaffUser
from app.models import RegistrationStatus as RS
from app.services import cnic, focal
from tests.reg_helpers import make_institute

TABLES = (
    "document, registration, seat_request, event_institute, staff_session, focal_person, audit_log, staff_user, "
    "photo, person, institute, otp"
)


@pytest.fixture
def last_seat(db_engine, monkeypatch):
    from app.config import get_settings

    monkeypatch.setenv("EMAIL_BACKEND", "memory")
    monkeypatch.setenv("ENFORCE_REGISTRATION_WINDOW", "false")
    get_settings.cache_clear()
    with Session(db_engine) as s:
        ei, _ = make_institute(s, short="RACE", domains=("race.edu.pk",), quota=1)
        st = s.scalars(select(Category).where(Category.code == "ST")).one()
        rids = []
        for i in (1, 2):
            p = Person(
                full_name=f"Racer {i}",
                email=f"r{i}@race.edu.pk",
                id_type=IdType.cnic,
                **cnic.protect(IdType.cnic, f"{i + 4}" * 13),
            )
            s.add(p)
            s.flush()
            r = Registration(
                event_id=ei.event_id,
                person_id=p.id,
                category_id=st.id,
                event_institute_id=ei.id,
                enrollment_no=f"R-{i}",
                status=RS.submitted,
            )
            s.add(r)
            s.flush()
            rids.append(r.id)
        user_id = s.scalars(select(StaffUser.id).where(StaffUser.username == "focal@race.edu.pk")).one()
        s.commit()
        ei_id = ei.id
    yield ei_id, user_id, rids
    with db_engine.begin() as c:
        c.execute(text(f"TRUNCATE {TABLES} CASCADE"))
    get_settings.cache_clear()


@pytest.mark.parametrize("round_", range(3))  # repeat: a race that passes once by luck should not pass three times
def test_last_seat_only_one_wins(db_engine, last_seat, round_):
    ei_id, user_id, rids = last_seat
    barrier = threading.Barrier(2)
    results: list[str] = []

    def worker(rid):
        with Session(db_engine) as s:
            user = s.get(StaffUser, user_id)
            barrier.wait()
            try:
                focal.approve(s, user, rid)
                s.commit()
                results.append("ok")
            except AppError as e:
                s.rollback()
                results.append(e.code)

    threads = [threading.Thread(target=worker, args=(r,)) for r in rids]
    for t in threads:
        t.start()
    for t in threads:
        t.join(20)
    assert sorted(results) == ["NO_SEATS_LEFT", "ok"]
    with Session(db_engine) as s:
        approved = s.scalar(
            select(func.count())
            .select_from(Registration)
            .where(Registration.event_institute_id == ei_id, Registration.status == RS.approved)
        )
        assert approved == 1
