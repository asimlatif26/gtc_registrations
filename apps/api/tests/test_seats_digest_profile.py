"""Seat requests (focal -> admin), admin seats overview, daily pending digest, focal profile and poster QR."""

import pytest
from sqlalchemy import select

from app.models import AuditLog, Registration, StaffRole, StaffUser
from app.services import auth
from app.services.digest import send_pending_digests
from tests.reg_helpers import make_institute, register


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


@pytest.fixture
def admin_h(db_session):
    db_session.add(
        StaffUser(
            username="admin@example.com",
            name="A",
            email="admin@example.com",
            role=StaffRole.admin,
            password_hash=auth.hash_password("correct-horse-1"),
        )
    )
    db_session.flush()
    return {"Authorization": f"Bearer {auth.login(db_session, 'admin@example.com', 'correct-horse-1')}"}


# --- Seat requests -------------------------------------------------------------------------------------------------
def test_seat_request_partial_grant_promotes_waitlist(client, db_session, outbox, admin_h):
    ei, h = make_institute(db_session, quota=1)
    _, a = register(client, outbox, ei, "a@fus.edu.pk", "35202-1111111-1", "E-1")
    _, b = register(client, outbox, ei, "b@fus.edu.pk", "35202-2222222-2", "E-2")
    client.post(f"/focal/registrations/{a}/approve", headers=h)
    client.post(f"/focal/registrations/{b}/waitlist", headers=h)

    r = client.post("/focal/seat-requests", json={"extra": 5, "reason": "Large department"}, headers=h)
    assert r.status_code == 201
    again = client.post("/focal/seat-requests", json={"extra": 1, "reason": "More"}, headers=h)
    assert again.status_code == 409  # one pending request at a time

    queue = client.get("/admin/seat-requests", headers=admin_h).json()
    assert [q["institute"]["short_name"] for q in queue] == ["FUS"]
    d = client.post(
        f"/admin/seat-requests/{queue[0]['id']}/decide", json={"granted": 2, "note": "Two for now"}, headers=admin_h
    )
    assert d.status_code == 200
    assert d.json()["status"] == "partially_approved" and d.json()["seat_quota"] == 3
    assert db_session.get(Registration, b).status == "submitted"  # waitlisted student back to Pending
    assert "seat request" in outbox[-1]["Subject"] and "Two for now" in outbox[-1].get_content()
    # decided once only
    assert (
        client.post(f"/admin/seat-requests/{queue[0]['id']}/decide", json={"granted": 1}, headers=admin_h).status_code
        == 409
    )
    assert client.get("/focal/seat-requests", headers=h).json()[0]["granted"] == 2


def test_seat_request_rejected_keeps_quota(client, db_session, outbox, admin_h):
    ei, h = make_institute(db_session, quota=4)
    client.post("/focal/seat-requests", json={"extra": 3, "reason": "More students"}, headers=h)
    sr = client.get("/admin/seat-requests", headers=admin_h).json()[0]
    d = client.post(f"/admin/seat-requests/{sr['id']}/decide", json={"granted": 0}, headers=admin_h).json()
    assert d["status"] == "rejected" and d["seat_quota"] == 4


def test_only_admins_decide(client, db_session, outbox):
    ei, h = make_institute(db_session)
    client.post("/focal/seat-requests", json={"extra": 3, "reason": "More students"}, headers=h)
    assert client.get("/admin/seat-requests", headers=h).status_code == 403


def test_admin_overview_has_counts_and_requests(client, db_session, outbox, admin_h):
    ei, h = make_institute(db_session, quota=2)
    register(client, outbox, ei, "a@fus.edu.pk", "35202-1111111-1", "E-1")
    client.post("/focal/seat-requests", json={"extra": 3, "reason": "More students"}, headers=h)
    rows = client.get("/admin/institutes", headers=admin_h).json()
    row = next(r for r in rows if r["short_code"] == "FUS")
    assert row["counts"]["submitted"] == 1 and row["seats_used"] == 0
    assert row["pending_seat_request"]["requested_extra"] == 3


# --- Digest --------------------------------------------------------------------------------------------------------
def test_digest_only_for_pending_and_once_a_day(client, db_session, outbox):
    a, _ = make_institute(db_session, short="AAA", domains=("aaa.edu.pk",), n=1)
    make_institute(db_session, short="BBB", domains=("bbb.edu.pk",), n=2)  # nobody pending
    register(client, outbox, a, "s@aaa.edu.pk", "35202-3333333-3", "E-1")
    outbox.clear()
    assert send_pending_digests(db_session) == 1
    assert outbox[-1]["To"] == "focal@aaa.edu.pk" and "1 student(s)" in outbox[-1]["Subject"]
    assert send_pending_digests(db_session) == 0  # same Pakistan day
    assert db_session.scalars(select(AuditLog).where(AuditLog.action == "digest.sent")).first()


# --- Profile and poster --------------------------------------------------------------------------------------------
def test_profile_update_validates_and_audits(client, db_session, outbox):
    ei, h = make_institute(db_session)
    p = client.get("/focal/institute", headers=h).json()
    assert p["short_name"] == "FUS" and p["email_domains"] == ["fus.edu.pk"]
    bad = {"lost_found_address": "1\n2\n3\n4", "lost_found_phone": "0511234567", "email_domains": []}
    assert client.patch("/focal/institute", json=bad, headers=h).status_code == 422
    good = {
        "lost_found_address": "Dept. of Botany\nBlock B, Room 12",
        "lost_found_phone": "051-7654321",
        "email_domains": ["@FUS.edu.pk", "stu.fus.edu.pk"],
    }
    r = client.patch("/focal/institute", json=good, headers=h).json()
    assert r["email_domains"] == ["fus.edu.pk", "stu.fus.edu.pk"] and r["lost_found_phone"] == "051-7654321"
    log = db_session.scalars(select(AuditLog).where(AuditLog.action == "institute.profile_update")).one()
    assert set(log.data) == {"lost_found_address", "lost_found_phone", "email_domains"}


def test_poster_qr_is_svg_of_join_link(client, db_session):
    ei, h = make_institute(db_session)
    r = client.get("/focal/poster-qr.svg", headers=h)
    assert r.status_code == 200 and r.headers["content-type"].startswith("image/svg+xml") and "<svg" in r.text
    assert 'xmlns="http://www.w3.org/2000/svg"' in r.text  # required for <img src=blob>
