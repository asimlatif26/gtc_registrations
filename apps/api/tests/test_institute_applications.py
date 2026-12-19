"""End-to-end: OTP -> application -> logo -> photo -> submit -> admin approve (50 seats, colour, join code)."""

import io
import re
from datetime import UTC, datetime, timedelta

import pytest
from PIL import Image
from sqlalchemy import select, text

from app.models import AuditLog, Event, FocalPerson, InstituteCatalog, InstituteType, Person, StaffRole, StaffUser
from app.services import auth
from tests.logo_factory import make_png


@pytest.fixture(autouse=True)
def _local_services(monkeypatch):
    """Emails to an in-memory outbox and object storage in a dict, so these tests need only Postgres."""
    from app.config import get_settings
    from app.services import notify, storage

    monkeypatch.setenv("EMAIL_BACKEND", "memory")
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
def _outbox():
    from app.services import notify

    return notify.OUTBOX


@pytest.fixture
def event(db_session):
    """The seeded GTC27 event, with applications already open."""
    ev = db_session.scalars(select(Event).where(Event.code == "GTC27")).one()
    ev.institute_applications_open_at = datetime.now(UTC) - timedelta(days=1)
    db_session.flush()
    return ev


@pytest.fixture
def admin_headers(db_session):
    u = StaffUser(
        username="admin@example.com",
        name="Test Admin",
        email="admin@example.com",
        role=StaffRole.admin,
        password_hash=auth.hash_password("correct-horse-1"),
    )
    db_session.add(u)
    db_session.flush()
    return {"Authorization": f"Bearer {auth.login(db_session, 'admin@example.com', 'correct-horse-1')}"}


def otp_token(client, outbox, email):
    assert client.post("/institute-applications/otp/request", json={"email": email}).status_code == 204
    code = re.search(r"\b(\d{6})\b", outbox[-1].get_content()).group(1)
    r = client.post("/institute-applications/otp/verify", json={"email": email, "code": code})
    assert r.status_code == 200, r.text
    return {"X-Application-Token": r.json()["application_token"]}


def payload(name="Fakeland University of Science", code="FUS", cnic="35202-1234567-1", domains=("fus.edu.pk",)):
    return {
        "institute": {
            "name": name,
            "short_name": code,
            "short_code": code.lower(),
            "type": "university",
            "city": "Islamabad",
            "email_domains": list(domains),
            "lost_found_address": "Dept. of Botany\nFakeland University\nIslamabad",
            "lost_found_phone": "051-1234567",
        },
        "focal": {
            "title": "Dr.",
            "full_name": "Test Focal",
            "designation": "Assistant Professor",
            "department": "Botany",
            "id_type": "cnic",
            "id_number": cnic,
            "mobile": "0300 1234567",
        },
        "seats_requested": 70,
        "seats_request_reason": "Large department",
    }


def jpeg(size=(800, 1000)):
    b = io.BytesIO()
    Image.new("RGB", size, (120, 140, 160)).save(b, "JPEG")
    return b.getvalue()


def full_application(client, outbox, email="focal@fus.edu.pk", **kw):
    h = otp_token(client, outbox, email)
    r = client.post("/institute-applications", json=payload(**kw), headers=h)
    assert r.status_code == 201, r.text
    app_id = r.json()["id"]
    r = client.post(
        f"/institute-applications/{app_id}/logo",
        headers=h,
        files={"file": ("logo.png", make_png(size=700, shapes=(((20, 110, 50), 0.7),)), "image/png")},
    )
    assert r.status_code == 200, r.text
    r = client.post(
        f"/institute-applications/{app_id}/photo", headers=h, files={"file": ("me.jpg", jpeg(), "image/jpeg")}
    )
    assert r.status_code == 204, r.text
    return app_id, h


def test_happy_path(client, db_session, event, admin_headers, _outbox):
    app_id, h = full_application(client, _outbox)
    r = client.get("/institute-applications/mine", headers=h)
    out = r.json()[0]
    assert out["status"] == "draft" and out["has_logo"] and out["has_photo"]
    assert out["institute"]["short_code"] == "FUS"
    assert out["focal"]["id_masked"].endswith("567-1") and "35202" not in str(out)
    swatches = out["colour_suggestions"]["swatches"]
    assert swatches and swatches[0]["contrast_white"] >= 4.5

    r = client.post(f"/institute-applications/{app_id}/submit", headers=h)
    assert r.json()["status"] == "applied"

    # cannot edit after submit
    r = client.put(f"/institute-applications/{app_id}", json=payload(), headers=h)
    assert r.json()["error"]["code"] == "NOT_EDITABLE"

    q = client.get("/admin/institute-applications?status=applied", headers=admin_headers).json()
    assert [a["id"] for a in q] == [app_id]

    colour = swatches[0]["hex"]
    r = client.post(
        f"/admin/institute-applications/{app_id}/approve", headers=admin_headers, json={"colour_hex": colour}
    )
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["status"] == "approved" and out["seat_quota"] == 50
    assert re.fullmatch(r"FUS-[23456789ABCDEFGHJKMNPQRSTUVWXYZ]{4}", out["join_code"])
    assert out["join_link"].endswith(f"/join/{out['join_code']}")

    fp = db_session.scalars(select(FocalPerson)).one()
    assert fp.active and fp.staff_user_id
    welcome = _outbox[-1].get_content()
    assert out["join_code"] in welcome and "50 student seats" in welcome
    token = re.search(r"set-password#(\S+)", welcome).group(1)
    assert (
        client.post("/auth/staff/set-password", json={"token": token, "password": "a-long-password"}).status_code == 204
    )
    r = client.post("/auth/staff/login", json={"username": "focal@fus.edu.pk", "password": "a-long-password"})
    assert r.status_code == 200
    # focal person is not an admin
    r = client.get("/admin/institutes", headers={"Authorization": f"Bearer {r.json()['access_token']}"})
    assert r.status_code == 403

    # public join lookup
    j = client.get(f"/join/{out['join_code'].lower()}").json()
    assert j["short_name"] == "FUS" and j["colour_hex"] == colour.upper()
    assert client.get(j["logo_url"]).headers["content-type"] == "image/png"

    actions = set(db_session.scalars(select(AuditLog.action)))
    assert {"institute_application.create", "institute_application.submit", "institute.approve"} <= actions


def test_id_number_encrypted_at_rest(client, db_session, event, _outbox):
    full_application(client, _outbox)
    p = db_session.scalars(select(Person)).one()
    assert b"3520212345671" not in p.id_number_enc and p.id_last4 == "5671"
    raw = db_session.execute(text("select row_to_json(person)::text from person")).scalar_one()
    assert "3520212345671" not in raw
    logs = db_session.execute(text("select coalesce(string_agg(data::text, ' '), '') from audit_log")).scalar_one()
    assert "3520212345671" not in logs and "1234567" not in logs


def test_submit_requires_logo_and_photo(client, event, _outbox):
    h = otp_token(client, _outbox, "focal@fus.edu.pk")
    app_id = client.post("/institute-applications", json=payload(), headers=h).json()["id"]
    r = client.post(f"/institute-applications/{app_id}/submit", headers=h)
    assert r.status_code == 422 and set(r.json()["error"]["fields"]) == {"logo", "photo"}


def test_one_focal_person_per_institute(client, event, admin_headers, _outbox):
    full_application(client, _outbox)
    h2 = otp_token(client, _outbox, "other@fus.edu.pk")
    r = client.post("/institute-applications", json=payload(cnic="61101-7654321-3", code="FUS2"), headers=h2)
    assert r.status_code == 409 and r.json()["error"]["code"] == "INSTITUTE_HAS_FOCAL"


def test_short_code_unique_and_duplicate_id(client, event, _outbox):
    full_application(client, _outbox)
    h2 = otp_token(client, _outbox, "x@other.edu.pk")
    r = client.post(
        "/institute-applications", json=payload(name="Other College", code="FUS", cnic="61101-7654321-3"), headers=h2
    )
    assert r.json()["error"]["fields"] == {"institute.short_code": "taken"}
    r = client.post("/institute-applications", json=payload(name="Other College", code="OC"), headers=h2)
    assert r.json()["error"]["code"] == "DUPLICATE_ID"


def test_applicant_cannot_see_others(client, event, _outbox):
    app_id, _ = full_application(client, _outbox)
    h2 = otp_token(client, _outbox, "nosy@example.com")
    assert client.get(f"/institute-applications/{app_id}/logo.png", headers=h2).status_code == 404
    assert client.post(f"/institute-applications/{app_id}/submit", headers=h2).status_code == 404


def test_bad_token_and_wrong_otp(client, event, _outbox):
    r = client.post("/institute-applications", json=payload(), headers={"X-Application-Token": "x.y"})
    assert r.status_code == 401
    client.post("/institute-applications/otp/request", json={"email": "a@example.com"})
    r = client.post("/institute-applications/otp/verify", json={"email": "a@example.com", "code": "000000"})
    real = re.search(r"\b(\d{6})\b", _outbox[-1].get_content()).group(1)
    assert r.status_code == 422 or real == "000000"


def test_request_changes_then_resubmit(client, event, admin_headers, _outbox):
    app_id, h = full_application(client, _outbox)
    client.post(f"/institute-applications/{app_id}/submit", headers=h)
    r = client.post(
        f"/admin/institute-applications/{app_id}/request-changes",
        headers=admin_headers,
        json={"reason": "Please upload a clearer logo."},
    )
    assert r.json()["status"] == "changes_requested"
    assert "clearer logo" in _outbox[-1].get_content()
    p = payload()
    p["institute"]["lost_found_phone"] = "051-7654321"
    assert client.put(f"/institute-applications/{app_id}", json=p, headers=h).status_code == 200
    assert client.post(f"/institute-applications/{app_id}/submit", headers=h).json()["status"] == "applied"


def test_reject(client, event, admin_headers, _outbox):
    app_id, h = full_application(client, _outbox)
    client.post(f"/institute-applications/{app_id}/submit", headers=h)
    r = client.post(
        f"/admin/institute-applications/{app_id}/reject",
        headers=admin_headers,
        json={"reason": "Not a botanical sciences department."},
    )
    assert r.json()["status"] == "rejected"
    # institute can be applied for again by someone else after a rejection
    h2 = otp_token(client, _outbox, "new@fus.edu.pk")
    r = client.post("/institute-applications", json=payload(cnic="61101-7654321-3", code="FUSB"), headers=h2)
    assert r.status_code == 201, r.text


def _approved(client, admin_headers, _outbox, **kw):
    app_id, h = full_application(client, _outbox, **kw)
    client.post(f"/institute-applications/{app_id}/submit", headers=h)
    r = client.post(
        f"/admin/institute-applications/{app_id}/approve",
        headers=admin_headers,
        json={"colour_hex": "#1F5F3A", "seat_quota": 60},
    )
    assert r.status_code == 200, r.text
    return app_id


def test_admin_seats_colour_email_rule_rotate(client, event, admin_headers, _outbox):
    app_id = _approved(client, admin_headers, _outbox)
    rows = client.get("/admin/institutes", headers=admin_headers).json()
    assert rows[0]["seat_quota"] == 60 and rows[0]["seats_used"] == 0
    assert client.patch(f"/admin/institutes/{app_id}/seats", json={"seat_quota": 80}, headers=admin_headers).json() == {
        "seat_quota": 80,
        "seats_used": 0,
    }
    r = client.patch(f"/admin/institutes/{app_id}/colour", json={"colour_hex": "#FFEE88"}, headers=admin_headers)
    assert r.status_code == 422 and r.json()["error"]["fields"]["colour_hex"]
    assert (
        client.patch(
            f"/admin/institutes/{app_id}/colour", json={"colour_hex": "#7A1F3D"}, headers=admin_headers
        ).status_code
        == 200
    )
    assert client.patch(
        f"/admin/institutes/{app_id}/email-rule", json={"require_institutional_email": False}, headers=admin_headers
    ).json() == {"require_institutional_email": False}
    old = rows[0]["join_code"]
    new = client.post(f"/admin/institutes/{app_id}/join-code/rotate", headers=admin_headers).json()["join_code"]
    assert new != old
    assert client.get(f"/join/{old}").json()["error"]["code"] == "INVALID_JOIN_CODE"
    assert client.get(f"/join/{new}").status_code == 200


def test_quota_cannot_go_below_used(client, event, admin_headers, _outbox, monkeypatch):
    app_id = _approved(client, admin_headers, _outbox)
    from app.services import seats

    monkeypatch.setattr(seats, "seats_used", lambda db, ei: 42)
    r = client.patch(f"/admin/institutes/{app_id}/seats", json={"seat_quota": 40}, headers=admin_headers)
    assert r.status_code == 409 and r.json()["error"]["code"] == "QUOTA_BELOW_USED"


def test_similar_colour_warning_in_admin_detail(client, event, admin_headers, _outbox):
    _approved(client, admin_headers, _outbox)
    app2, h2 = full_application(
        client,
        _outbox,
        email="f@green.edu.pk",
        name="Green Valley College",
        code="GVC",
        cnic="61101-7654321-3",
        domains=("green.edu.pk",),
    )
    client.post(f"/institute-applications/{app2}/submit", headers=h2)
    d = client.get(f"/admin/institute-applications/{app2}", headers=admin_headers).json()
    sims = d["colour_suggestions"]["swatches"][0]["similar_to"]
    assert sims and sims[0]["institute"] == "FUS"


def test_admin_requires_login(client, event):
    assert client.get("/admin/institute-applications").status_code == 401


def test_catalog_search(client, db_session, event):
    db_session.add_all(
        [
            InstituteCatalog(name="Fakeland University", city="Lahore", type=InstituteType.university),
            InstituteCatalog(name="Sample Science College", city="Islamabad", type=InstituteType.college),
        ]
    )
    db_session.flush()
    assert [c["name"] for c in client.get("/institutes/catalog?q=fake").json()] == ["Fakeland University"]


def test_audit_log_is_append_only(db_session, event):
    from app.services import audit

    audit.log(db_session, "x.test", "event", event.id)
    db_session.flush()
    with pytest.raises(Exception, match="append-only"):
        db_session.execute(text("update audit_log set action = 'y'"))


def test_update_keeps_id_and_mobile_when_blank(client, db_session, event, _outbox):
    app_id, h = full_application(client, _outbox)
    p = payload()
    p["focal"]["id_number"] = None
    p["focal"]["mobile"] = None
    p["focal"]["designation"] = "Professor"
    r = client.put(f"/institute-applications/{app_id}", json=p, headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["focal"]["designation"] == "Professor" and r.json()["focal"]["mobile_last4"] == "4567"
    assert db_session.scalars(select(Person)).one().id_last4 == "5671"


def test_create_requires_id_number(client, event, _outbox):
    h = otp_token(client, _outbox, "focal@fus.edu.pk")
    p = payload()
    p["focal"]["id_number"] = None
    r = client.post("/institute-applications", json=p, headers=h)
    assert r.status_code == 422 and "focal.id_number" in r.json()["error"]["fields"]


def test_admin_enters_institute_on_behalf_and_focal_card_is_issued(client, db_session, event, admin_headers, _outbox):
    from app.models import Card, Registration

    # No email code: the admin gets an application token for the focal person's email.
    assert client.post("/admin/institute-applications/on-behalf", json={"email": "x@y.pk"}).status_code == 401
    r = client.post(
        "/admin/institute-applications/on-behalf", json={"email": "Focal@FUS.edu.pk"}, headers=admin_headers
    )
    assert r.status_code == 200, r.text
    h = {"X-Application-Token": r.json()["application_token"]}
    assert db_session.scalars(select(AuditLog).where(AuditLog.action == "institute.admin_entry")).first()

    app_id = client.post("/institute-applications", json=payload(), headers=h).json()["id"]
    client.post(
        f"/institute-applications/{app_id}/logo",
        headers=h,
        files={"file": ("logo.png", make_png(size=700, shapes=(((20, 110, 50), 0.7),)), "image/png")},
    )
    client.post(f"/institute-applications/{app_id}/photo", headers=h, files={"file": ("me.jpg", jpeg(), "image/jpeg")})
    assert client.post(f"/institute-applications/{app_id}/submit", headers=h).json()["status"] == "applied"
    colour = client.get("/institute-applications/mine", headers=h).json()[0]["colour_suggestions"]["swatches"][0]["hex"]
    r = client.post(
        f"/admin/institute-applications/{app_id}/approve", headers=admin_headers, json={"colour_hex": colour}
    )
    assert r.status_code == 200, r.text

    fp = db_session.scalars(select(FocalPerson)).one()
    reg = db_session.scalars(select(Registration).where(Registration.person_id == fp.person_id)).one()
    assert reg.status.value == "approved" and reg.attendee_code.startswith("GTC27-FUS-")
    assert db_session.scalars(select(Card).where(Card.registration_id == reg.id)).first()
    assert "set-password" in _outbox[-1].get_content()


def test_on_behalf_refuses_existing_staff_email(client, db_session, event, admin_headers):
    db_session.add(
        StaffUser(
            username="desk.person", name="Desk", email="desk.person@example.com", role=StaffRole.desk, active=True
        )
    )
    db_session.flush()
    r = client.post(
        "/admin/institute-applications/on-behalf", json={"email": "desk.person@example.com"}, headers=admin_headers
    )
    assert r.status_code == 409


def test_domains_are_optional_but_needed_for_the_strict_rule(client, db_session, event, admin_headers, _outbox):
    app_id, h = full_application(client, _outbox, domains=())
    assert client.post(f"/institute-applications/{app_id}/submit", headers=h).json()["status"] == "applied"
    r = client.patch(
        f"/admin/institutes/{app_id}/email-rule", json={"require_institutional_email": True}, headers=admin_headers
    )
    assert r.status_code == 422
