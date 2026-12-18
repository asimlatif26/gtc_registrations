"""Phase 2: student registration by join code, focal review within seats, waitlist (INSTITUTES_AND_FOCAL_PERSONS)."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.models import AuditLog, Document, Event, Person, Registration, StaffRole, StaffUser
from app.services import auth, codes
from tests.reg_helpers import form, jpeg, make_institute, register, student_token


@pytest.fixture(autouse=True)
def _local_services(monkeypatch):
    """Memory email + dict object storage, so these tests need only Postgres."""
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
    yield blobs
    get_settings.cache_clear()


@pytest.fixture
def outbox():
    from app.services import notify

    return notify.OUTBOX


# --- Student side --------------------------------------------------------------------------------------------------
def test_student_happy_path(client, db_session, outbox, _local_services):
    ei, _ = make_institute(db_session)
    h, rid = register(client, outbox, ei, "ali@fus.edu.pk", "35202-7654321-1", "fus-2023-0001")
    me = client.get("/me/registrations/current", headers=h).json()
    assert me["status"] == "submitted"
    assert me["enrollment_no"] == "FUS-2023-0001"  # normalised
    assert me["institutional_email_verified"] is True
    assert me["id_masked"].endswith("321-1") and "7654321" not in str(me)
    assert "received" in outbox[-1]["Subject"]
    # Rule 1: student card stored only as ciphertext
    reg = db_session.get(Registration, rid)
    doc = db_session.get(Document, reg.student_card_doc_id)
    blob = _local_services[doc.object_key]
    assert not blob.startswith(b"\xff\xd8") and b"JFIF" not in blob
    assert client.get("/me/student-card.jpg", headers=h).content.startswith(b"\xff\xd8")


def test_any_email_accepted_and_flagged(client, db_session, outbox):
    """DECISIONS Q1: personal emails are accepted; the institutional-email marker tells the focal person."""
    ei, _ = make_institute(db_session)
    h = student_token(client, outbox, "ali@gmail.com", ei.join_code)
    r = client.post("/me/registrations", json=form(ei.join_code), headers=h)
    assert r.status_code == 201 and r.json()["institutional_email_verified"] is False


def test_subdomain_counts_as_institutional(client, db_session, outbox):
    ei, _ = make_institute(db_session)
    h = student_token(client, outbox, "ali@stu.fus.edu.pk", ei.join_code)
    r = client.post("/me/registrations", json=form(ei.join_code), headers=h)
    assert r.json()["institutional_email_verified"] is True
    # look-alike domains are not subdomains
    from app.services.registration import domain_matches

    assert not domain_matches(ei.institute, "x@evilfus.edu.pk")


def test_strict_rule_when_admin_switches_it_on(client, db_session, outbox):
    ei, _ = make_institute(db_session, short="STR", require_email=True)
    r = client.post("/registrations/otp/request", json={"email": "ali@gmail.com", "join_code": ei.join_code})
    assert r.status_code == 422 and r.json()["error"]["code"] == "EMAIL_DOMAIN_NOT_ALLOWED"


def test_invalid_join_code(client, db_session):
    r = client.post("/registrations/otp/request", json={"email": "a@fus.edu.pk", "join_code": "NOPE-0000"})
    assert r.status_code == 404 and r.json()["error"]["code"] == "INVALID_JOIN_CODE"


def test_registration_window_enforced(client, db_session, monkeypatch):
    from app.config import get_settings

    ei, _ = make_institute(db_session)
    monkeypatch.setenv("ENFORCE_REGISTRATION_WINDOW", "true")
    get_settings.cache_clear()
    ev = db_session.scalars(select(Event).where(Event.code == "GTC27")).one()
    ev.registration_opens_at = datetime.now(UTC) + timedelta(days=1)
    db_session.flush()
    r = client.post("/registrations/otp/request", json={"email": "a@fus.edu.pk", "join_code": ei.join_code})
    assert r.status_code == 403 and r.json()["error"]["code"] == "REGISTRATION_CLOSED"


def test_duplicates(client, db_session, outbox):
    ei, _ = make_institute(db_session)
    register(client, outbox, ei, "one@fus.edu.pk", "35202-1111111-1", "E-1")
    # same enrollment number at the same institute
    h = student_token(client, outbox, "two@fus.edu.pk", ei.join_code)
    r = client.post("/me/registrations", json=form(ei.join_code, "35202-2222222-2", "e-1"), headers=h)
    assert r.status_code == 409 and r.json()["error"]["code"] == "DUPLICATE_ENROLLMENT"
    # same CNIC, different email
    r = client.post("/me/registrations", json=form(ei.join_code, "35202-1111111-1", "E-2"), headers=h)
    assert r.status_code == 409 and r.json()["error"]["code"] == "DUPLICATE_ID"
    # same person twice
    h1 = {"X-Registrant-Token": auth.make_app_token("one@fus.edu.pk", "registrant")}  # OTP is rate limited
    r = client.post("/me/registrations", json=form(ei.join_code, "35202-1111111-1", "E-3"), headers=h1)
    assert r.status_code == 409 and r.json()["error"]["code"] == "ALREADY_REGISTERED"


def test_submit_needs_photo_and_card(client, db_session, outbox):
    ei, _ = make_institute(db_session)
    h = student_token(client, outbox, "a@fus.edu.pk", ei.join_code)
    assert client.post("/me/registrations", json=form(ei.join_code), headers=h).status_code == 201
    r = client.post("/me/registrations/current/submit", headers=h)
    assert r.status_code == 422 and set(r.json()["error"]["fields"]) == {"photo", "student_card"}


def test_application_token_is_not_a_registrant_token(client, db_session):
    ei, _ = make_institute(db_session)
    h = {"X-Registrant-Token": auth.make_app_token("a@fus.edu.pk")}  # purpose "apply"
    assert client.get("/me/registrations/current", headers=h).status_code == 401


def test_focal_person_cannot_register_as_student(client, db_session, outbox):
    ei, _ = make_institute(db_session)
    h = student_token(client, outbox, "focal@fus.edu.pk", ei.join_code)
    assert client.post("/me/registrations", json=form(ei.join_code), headers=h).status_code == 409


def test_bad_student_card_rejected(client, db_session, outbox):
    ei, _ = make_institute(db_session)
    h = student_token(client, outbox, "a@fus.edu.pk", ei.join_code)
    client.post("/me/registrations", json=form(ei.join_code), headers=h)
    r = client.post("/me/student-card", headers=h, files={"file": ("c.pdf", b"%PDF-1.4 fake", "application/pdf")})
    assert r.status_code == 422
    import io

    from PIL import Image

    b = io.BytesIO()
    Image.new("RGB", (1000, 640), (200, 200, 200)).save(b, "WEBP")
    r = client.post("/me/student-card", headers=h, files={"file": ("c.webp", b.getvalue(), "image/webp")})
    assert r.status_code == 422  # DECISIONS Q2: JPEG or PNG only


# --- Focal side ----------------------------------------------------------------------------------------------------
def test_focal_sees_only_own_institute(client, db_session, outbox):
    a, ha = make_institute(db_session, short="AAA", domains=("aaa.edu.pk",), n=1)
    b, hb = make_institute(db_session, short="BBB", domains=("bbb.edu.pk",), n=2)
    _, rid_b = register(client, outbox, b, "s@bbb.edu.pk", "35202-3333333-3", "B-1")
    assert client.get("/focal/registrations", headers=ha).json() == []
    for path in ("", "/student-card", "/photo.jpg"):
        assert client.get(f"/focal/registrations/{rid_b}{path}", headers=ha).status_code == 404
    assert client.post(f"/focal/registrations/{rid_b}/approve", headers=ha).status_code == 404
    rows = client.get("/focal/registrations", headers=hb).json()
    assert [r["id"] for r in rows] == [rid_b]


def test_detail_masks_id_and_is_audited(client, db_session, outbox):
    ei, h = make_institute(db_session)
    _, rid = register(client, outbox, ei, "s@fus.edu.pk", "35202-7654321-1", "E-1")
    d = client.get(f"/focal/registrations/{rid}", headers=h).json()
    assert "7654321" not in str(d) and d["id_masked"].endswith("321-1")
    assert "1234567" not in str(d) and d["mobile_last4"] == "4567"  # no full phone for focal persons
    assert client.get(f"/focal/registrations/{rid}/student-card", headers=h).content.startswith(b"\xff\xd8")
    actions = set(db_session.scalars(select(AuditLog.action).where(AuditLog.entity_id == str(rid))))
    assert {"registration.view", "registration.student_card_view"} <= actions


def test_approve_within_seats_and_codes(client, db_session, outbox):
    ei, h = make_institute(db_session, quota=2)
    rids = [
        register(client, outbox, ei, f"s{i}@fus.edu.pk", f"35202-{i}{i}{i}{i}{i}{i}{i}-{i}", f"E-{i}")[1]
        for i in range(1, 4)
    ]
    got = [client.post(f"/focal/registrations/{r}/approve", headers=h) for r in rids]
    assert [g.status_code for g in got] == [200, 200, 409]
    assert got[2].json()["error"]["code"] == "NO_SEATS_LEFT"
    c1, c2 = got[0].json()["attendee_code"], got[1].json()["attendee_code"]
    assert c1.startswith("GTC27-FUS-00001-") and c2.startswith("GTC27-FUS-00002-")
    assert codes.attendee_code_valid(c1) and codes.attendee_code_valid(c2)
    ov = client.get("/focal/overview", headers=h).json()
    assert (ov["seats_used"], ov["seats_left"]) == (2, 0)
    assert "approved" in outbox[-1]["Subject"] or "approved" in outbox[-2]["Subject"]


def test_bulk_approve_stops_at_seats(client, db_session, outbox):
    ei, h = make_institute(db_session, quota=2)
    rids = [
        register(client, outbox, ei, f"s{i}@fus.edu.pk", f"35202-{i}{i}{i}{i}{i}{i}{i}-{i}", f"E-{i}")[1]
        for i in range(1, 4)
    ]
    r = client.post("/focal/registrations/bulk-approve", json={"ids": rids}, headers=h).json()
    assert len(r["approved"]) == 2 and r["skipped"] == [{"id": rids[2], "reason": "no_seats_left"}]


def test_waitlist_promoted_when_seat_frees(client, db_session, outbox):
    ei, h = make_institute(db_session, quota=1)
    _, first = register(client, outbox, ei, "s1@fus.edu.pk", "35202-1111111-1", "E-1")
    _, second = register(client, outbox, ei, "s2@fus.edu.pk", "35202-2222222-2", "E-2")
    assert client.post(f"/focal/registrations/{first}/approve", headers=h).status_code == 200
    assert client.post(f"/focal/registrations/{second}/waitlist", headers=h).json()["status"] == "waitlisted"
    r = client.post(f"/focal/registrations/{first}/revoke", json={"reason": "Not attending"}, headers=h)
    assert r.json()["status"] == "revoked"
    assert db_session.get(Registration, second).status == "submitted"  # back to Pending, not auto-approved
    assert client.post(f"/focal/registrations/{second}/approve", headers=h).status_code == 200


def test_withdraw_frees_seat(client, db_session, outbox):
    ei, h = make_institute(db_session, quota=1)
    h1, first = register(client, outbox, ei, "s1@fus.edu.pk", "35202-1111111-1", "E-1")
    _, second = register(client, outbox, ei, "s2@fus.edu.pk", "35202-2222222-2", "E-2")
    client.post(f"/focal/registrations/{first}/approve", headers=h)
    client.post(f"/focal/registrations/{second}/waitlist", headers=h)
    assert client.post("/me/registrations/current/withdraw", headers=h1).json()["status"] == "withdrawn"
    assert db_session.get(Registration, second).status == "submitted"


def test_request_changes_then_resubmit(client, db_session, outbox):
    ei, h = make_institute(db_session)
    hs, rid = register(client, outbox, ei, "s@fus.edu.pk", "35202-1111111-1", "E-1")
    r = client.post(f"/focal/registrations/{rid}/request-changes", json={"reason": "ID card is blurry"}, headers=h)
    assert r.json()["status"] == "changes_requested"
    me = client.get("/me/registrations/current", headers=hs).json()
    assert me["editable"] and me["review_note"] == "ID card is blurry"
    client.post("/me/student-card", headers=hs, files={"file": ("c.jpg", jpeg((1200, 760)), "image/jpeg")})
    assert client.post("/me/registrations/current/submit", headers=hs).json()["status"] == "submitted"


def test_approved_registration_is_not_editable(client, db_session, outbox):
    ei, h = make_institute(db_session)
    hs, rid = register(client, outbox, ei, "s@fus.edu.pk", "35202-1111111-1", "E-1")
    client.post(f"/focal/registrations/{rid}/approve", headers=h)
    body = form(ei.join_code)
    body.pop("join_code")
    assert client.patch("/me/registrations/current", json=body, headers=hs).status_code == 409


def test_focal_endpoints_reject_other_roles(client, db_session):
    u = StaffUser(
        username="adm@example.com",
        name="A",
        email="adm@example.com",
        role=StaffRole.admin,
        password_hash=auth.hash_password("correct-horse-1"),
    )
    db_session.add(u)
    db_session.flush()
    h = {"Authorization": f"Bearer {auth.login(db_session, 'adm@example.com', 'correct-horse-1')}"}
    assert client.get("/focal/overview", headers=h).status_code == 403
    assert client.get("/focal/overview").status_code == 401


def test_approval_closed(client, db_session, outbox, monkeypatch):
    from app.config import get_settings

    ei, h = make_institute(db_session)
    _, rid = register(client, outbox, ei, "s@fus.edu.pk", "35202-1111111-1", "E-1")
    monkeypatch.setenv("ENFORCE_REGISTRATION_WINDOW", "true")
    get_settings.cache_clear()
    ev = db_session.scalars(select(Event).where(Event.code == "GTC27")).one()
    ev.focal_approval_closes_at = datetime.now(UTC) - timedelta(minutes=1)
    db_session.flush()
    r = client.post(f"/focal/registrations/{rid}/approve", headers=h)
    assert r.status_code == 403 and r.json()["error"]["code"] == "APPROVAL_CLOSED"


def test_person_id_never_stored_in_plaintext(client, db_session, outbox):
    ei, _ = make_institute(db_session)
    register(client, outbox, ei, "s@fus.edu.pk", "35202-7654321-1", "E-1")
    p = db_session.scalars(select(Person).where(Person.email == "s@fus.edu.pk")).one()
    assert b"3520276543211" not in p.id_number_enc and p.id_last4 == "3211"


def test_attendee_code_check_character():
    c = codes.attendee_code("GTC27", "QAU", 41)
    assert codes.attendee_code_valid(c)
    assert not codes.attendee_code_valid(c.replace("00041", "00014"))  # swapped digits
    assert not codes.attendee_code_valid(c.replace("00041", "00042"))  # single typo


def test_returning_student_sign_in_without_join_code(client, db_session, outbox):
    ei, _ = make_institute(db_session)
    register(client, outbox, ei, "back@fus.edu.pk", "35202-1111111-1", "E-1")
    n = len(outbox)
    # unknown email: same 204, no email sent (no enumeration)
    assert client.post("/registrations/otp/request", json={"email": "nobody@x.pk"}).status_code == 204
    assert len(outbox) == n
    # registered email: also 204, even when rate limited (a 429 would reveal that this email registered)
    for _ in range(2):
        assert client.post("/registrations/otp/request", json={"email": "back@fus.edu.pk"}).status_code == 204
