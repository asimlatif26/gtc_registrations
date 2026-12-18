"""Help desk: lookup, desk hand-over, slip binding, walk-ins (DESK_OPERATIONS.md)."""

from datetime import UTC, datetime

import pytest
from sqlalchemy import select

from app.models import EntrySlip, Registration, StaffRole, StaffUser
from app.services import auth, cards, slips, verification
from tests.reg_helpers import jpeg, make_institute, register

DAY3 = datetime(2027, 1, 21, 6, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _local_services(monkeypatch):
    from app.config import get_settings
    from app.services import notify, storage

    monkeypatch.setenv("EMAIL_BACKEND", "memory")
    monkeypatch.setenv("ENFORCE_REGISTRATION_WINDOW", "false")
    get_settings.cache_clear()
    blobs: dict[str, bytes] = {}

    def put(prefix, data, ext):
        key = f"{prefix}/{len(blobs)}.{ext}"
        blobs[key] = data
        return key

    monkeypatch.setattr(storage, "put", put)
    monkeypatch.setattr(storage, "get", lambda key: blobs[key])
    notify.OUTBOX.clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def outbox():
    from app.services import notify

    return notify.OUTBOX


def staff(db, role, name):
    u = StaffUser(
        username=f"{name}@example.com",
        name=name,
        email=f"{name}@example.com",
        role=role,
        password_hash=auth.hash_password("correct-horse-1"),
    )
    db.add(u)
    db.flush()
    return u, {"Authorization": f"Bearer {auth.login(db, u.username, 'correct-horse-1')}"}


@pytest.fixture
def ctx(client, db_session, outbox):
    ei, fh = make_institute(db_session, quota=2)
    _, rid = register(client, outbox, ei, "ali.khan@x.edu.pk", "35202-1234567-1", "E-77")
    assert client.post(f"/focal/registrations/{rid}/approve", headers=fh).status_code == 200
    reg = db_session.get(Registration, rid)
    desk_u, dh = staff(db_session, StaffRole.desk, "desk1")
    admin_u, ah = staff(db_session, StaffRole.admin, "boss1")
    slips.generate(db_session, admin_u, 3)
    return {"ei": ei, "fh": fh, "reg": reg, "dh": dh, "ah": ah}


# --- Lookup --------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("q", ["35202-1234567-1", "3520212345671", "E-77", "e-77", "Test Stud"])
def test_lookup_by_cnic_enrollment_or_name(client, ctx, q):
    rows = client.get("/desk/lookup", params={"q": q}, headers=ctx["dh"]).json()
    assert [r["id"] for r in rows] == [str(ctx["reg"].id)]
    r = rows[0]
    assert r["email"].startswith("al•••@") and r["phone"].endswith("4567") and "0300" not in r["phone"]
    assert r["id_masked"].endswith("567-1") and "1234567" not in str(r)


def test_lookup_by_code_and_scanned_card(client, db_session, ctx):
    reg = ctx["reg"]
    assert client.get("/desk/lookup", params={"q": reg.attendee_code}, headers=ctx["dh"]).json()[0]["id"] == str(reg.id)
    token = cards.ensure(db_session, reg).token
    assert client.get("/desk/lookup", params={"q": token}, headers=ctx["dh"]).json()[0]["id"] == str(reg.id)


def test_lookup_rules(client, ctx):
    assert client.get("/desk/lookup", params={"q": "ab"}, headers=ctx["dh"]).status_code == 422
    assert client.get("/desk/lookup", params={"q": "Test"}, headers=ctx["fh"]).status_code == 403  # focal ≠ desk


def test_desk_handover(client, ctx):
    r = client.post(f"/desk/handovers/{ctx['reg'].id}", headers=ctx["dh"])
    assert r.status_code == 200 and r.json()["handed_over_method"] == "desk"
    assert client.post(f"/desk/handovers/{ctx['reg'].id}", headers=ctx["dh"]).status_code == 409


# --- Slips ---------------------------------------------------------------------------------------------------------
def test_bind_slip_then_rebind_voids_previous(client, db_session, ctx):
    s1, s2, _ = db_session.scalars(select(EntrySlip).order_by(EntrySlip.serial)).all()
    body = {"slip_token": s1.token, "registration_id": str(ctx["reg"].id), "days": [3], "reason": "lost_card"}
    r = client.post("/desk/slips/bind", json=body, headers=ctx["dh"])
    assert r.status_code == 200 and r.json()["bound_serial"] == s1.serial and r.json()["handed_over_method"] == "slip"
    assert verification.verify_token(db_session, s1.token, check_day=True, now=DAY3).result == "valid"
    # the same slip can't be bound twice
    assert client.post("/desk/slips/bind", json=body, headers=ctx["dh"]).status_code == 409
    # a new slip (typed serial) replaces the old one
    body2 = {"serial": s2.serial.lower(), "registration_id": str(ctx["reg"].id), "days": [3], "reason": "correction"}
    assert client.post("/desk/slips/bind", json=body2, headers=ctx["dh"]).status_code == 200
    db_session.refresh(s1)
    assert s1.status == "voided"
    assert verification.verify_token(db_session, s1.token, check_day=True, now=DAY3).result == "slip_voided"


def test_bind_rejects_cards_and_unapproved(client, db_session, ctx, outbox):
    s1 = db_session.scalars(select(EntrySlip).order_by(EntrySlip.serial)).first()
    card_token = cards.ensure(db_session, ctx["reg"]).token
    bad = {"slip_token": card_token, "registration_id": str(ctx["reg"].id), "days": [1], "reason": "walk_in"}
    assert client.post("/desk/slips/bind", json=bad, headers=ctx["dh"]).status_code == 422
    _, pending = register(client, outbox, ctx["ei"], "p@x.edu.pk", "35202-2222222-2", "E-2")
    body = {"slip_token": s1.token, "registration_id": pending, "days": [1], "reason": "walk_in"}
    assert client.post("/desk/slips/bind", json=body, headers=ctx["dh"]).status_code == 409


# --- Walk-ins ------------------------------------------------------------------------------------------------------
def walk_in_body(ei, **kw):
    b = {
        "event_institute_id": str(ei.id),
        "email": "walkin@gmail.com",
        "full_name": "Walk In Student",
        "gender": "male",
        "city": "Islamabad",
        "id_type": "cnic",
        "id_number": "35202-5555555-5",
        "mobile": "0301 5555555",
        "enrollment_no": "W-1",
        "department": "Botany",
        "programme": "BS Botany",
        "semester": "2",
        "days": [3],
    }
    return b | kw


def test_walk_in_admin_approves_then_slip(client, db_session, ctx, outbox):
    r = client.post("/desk/walk-ins", json=walk_in_body(ctx["ei"]), headers=ctx["dh"])
    assert r.status_code == 201 and r.json()["status"] == "submitted" and r.json()["source"] == "onsite"
    wid = r.json()["id"]
    assert (
        client.post(
            f"/desk/walk-ins/{wid}/photo", headers=ctx["dh"], files={"file": ("p.jpg", jpeg(), "image/jpeg")}
        ).status_code
        == 204
    )
    # desk can't approve (S5: admin approves)
    assert client.post(f"/admin/walk-ins/{wid}/approve", headers=ctx["dh"]).status_code == 403
    assert [w["id"] for w in client.get("/admin/walk-ins", headers=ctx["ah"]).json()] == [wid]
    a = client.post(f"/admin/walk-ins/{wid}/approve", headers=ctx["ah"])
    assert a.status_code == 200 and a.json()["status"] == "approved"
    assert "walk-in approved" in outbox[-1]["Subject"]  # focal person informed
    s = db_session.scalars(select(EntrySlip).order_by(EntrySlip.serial)).first()
    b = client.post(
        "/desk/slips/bind",
        json={"slip_token": s.token, "registration_id": wid, "days": [3], "reason": "walk_in"},
        headers=ctx["dh"],
    )
    assert b.status_code == 200


def test_walk_in_seat_rules_and_duplicates(client, db_session, ctx, outbox):
    # quota 2, one used: the first walk-in fits, the second hits NO_SEATS_LEFT at approval
    w1 = client.post("/desk/walk-ins", json=walk_in_body(ctx["ei"]), headers=ctx["dh"]).json()["id"]
    w2 = client.post(
        "/desk/walk-ins",
        json=walk_in_body(ctx["ei"], email="w2@gmail.com", id_number="35202-6666666-6", enrollment_no="W-2"),
        headers=ctx["dh"],
    ).json()["id"]
    assert client.post(f"/admin/walk-ins/{w1}/approve", headers=ctx["ah"]).status_code == 200
    assert client.post(f"/admin/walk-ins/{w2}/approve", headers=ctx["ah"]).json()["error"]["code"] == "NO_SEATS_LEFT"
    dup = client.post("/desk/walk-ins", json=walk_in_body(ctx["ei"], email="ali.khan@x.edu.pk"), headers=ctx["dh"])
    assert dup.status_code == 409
