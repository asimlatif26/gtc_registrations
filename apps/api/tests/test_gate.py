"""Gate check, entries, roster and staff accounts (VERIFIER_APP.md, QR_SPEC §4)."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from app.errors import AppError
from app.models import AuditLog, Registration, StaffRole, StaffUser
from app.services import auth, cards, gate
from tests.reg_helpers import make_institute, register

DAY1 = datetime(2027, 1, 19, 6, 0, tzinfo=UTC)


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
def setup(client, db_session, outbox):
    ei, h = make_institute(db_session)
    _, rid = register(client, outbox, ei, "s@x.edu.pk", "35202-1111111-1", "E-1")
    assert client.post(f"/focal/registrations/{rid}/approve", headers=h).status_code == 200
    reg = db_session.get(Registration, rid)
    card = cards.ensure(db_session, reg)
    g, gh = staff(db_session, StaffRole.gate, "gate1")
    a, ah = staff(db_session, StaffRole.admin, "super1")
    return {"ei": ei, "fh": h, "reg": reg, "card": card, "gate": g, "gh": gh, "admin": a, "ah": ah}


def entry(reg, result="admitted", **kw):
    return {
        "client_id": uuid.uuid4().hex,
        "registration_id": str(reg.id),
        "card_version": 1,
        "credential": "card",
        "result": result,
        "scanned_at": DAY1.isoformat(),
        **kw,
    }


# --- Check ---------------------------------------------------------------------------------------------------------
def test_check_shows_full_details_for_security(db_session, setup):
    out = gate.check(db_session, setup["gate"], setup["card"].token, None, at=DAY1)
    assert out["result"] == "valid" and out["colour"] == "green" and out["suggested_result"] == "admitted"
    p = out["person"]
    assert p["full_name"] == "Test Student" and p["enrollment_no"] == "E-1" and p["id_masked"].endswith("111-1")
    assert p["institute"]["short_code"] == "FUS" and p["focal_person"]["name"] == "Focal FUS"
    assert "Card not marked as handed over" in out["notes"]  # T8: note, not a block
    assert "11111111" not in str(out)  # never the full ID
    assert out["scanned_card_version"] == p["card_version"] == 1


def test_reentry_same_day_is_green_and_logged(client, db_session, setup):
    r = client.post("/verify/entries", json={"entries": [entry(setup["reg"])]}, headers=setup["gh"])
    assert r.json() == {"stored": 1, "duplicates": 0}
    out = gate.check(db_session, setup["gate"], setup["card"].token, None, at=DAY1 + timedelta(hours=2))
    assert out["colour"] == "green" and "Re-entry" in out["notes"] and out["suggested_result"] == "reentry"
    assert len(out["entries_today"]) == 1
    nextday = gate.check(db_session, setup["gate"], setup["card"].token, None, at=DAY1 + timedelta(days=1))
    assert "Re-entry" not in nextday["notes"]


def test_entries_are_idempotent_for_offline_resync(client, db_session, setup):
    e = entry(setup["reg"], offline=True)
    client.post("/verify/entries", json={"entries": [e]}, headers=setup["gh"])
    again = client.post("/verify/entries", json={"entries": [e]}, headers=setup["gh"]).json()
    assert again == {"stored": 0, "duplicates": 1}


def test_override_needs_supervisor_and_reason(client, db_session, setup):
    ov = entry(setup["reg"], "manual_override", override_reason="Checked CNIC, card damaged")
    assert client.post("/verify/entries", json={"entries": [ov]}, headers=setup["gh"]).status_code == 403
    no_reason = entry(setup["reg"], "manual_override")
    assert client.post("/verify/entries", json={"entries": [no_reason]}, headers=setup["ah"]).status_code == 422
    assert client.post("/verify/entries", json={"entries": [ov]}, headers=setup["ah"]).json()["stored"] == 1


def test_gate_api_rejects_other_roles(client, db_session, setup):
    _, dh = staff(db_session, StaffRole.desk, "desk1")
    for h in (setup["fh"], dh):
        assert client.post("/verify/check", json={"code": setup["reg"].attendee_code}, headers=h).status_code == 403
        assert client.get("/verify/roster", headers=h).status_code == 403
    assert client.post("/verify/check", json={"code": "x"}).status_code == 401


def test_check_by_code_over_http_is_audited(client, db_session, setup):
    r = client.post("/verify/check", json={"code": setup["reg"].attendee_code}, headers=setup["gh"])
    assert r.status_code == 200 and r.json()["person"]["attendee_code"] == setup["reg"].attendee_code
    assert db_session.query(AuditLog).filter(AuditLog.action == "gate.check").count() == 1


def test_student_card_supervisor_only(client, db_session, setup):
    rid = setup["reg"].id
    assert client.get(f"/verify/registrations/{rid}/student-card", headers=setup["gh"]).status_code == 403
    r = client.get(f"/verify/registrations/{rid}/student-card", headers=setup["ah"])
    assert r.status_code == 200 and r.content.startswith(b"\xff\xd8")


# --- Roster --------------------------------------------------------------------------------------------------------
def test_roster_full_delta_and_removals(client, db_session, setup, outbox):
    ei = setup["ei"]
    full = client.get("/verify/roster", headers=setup["gh"]).json()
    codes = {p["attendee_code"] for p in full["people"]}
    assert setup["reg"].attendee_code in codes
    assert all("id_number" not in p and "1111111" not in str(p) for p in full["people"])
    # pending students are not on the roster
    _, pending = register(client, outbox, ei, "p@x.edu.pk", "35202-2222222-2", "E-2")
    full2 = client.get("/verify/roster", headers=setup["gh"]).json()
    assert pending not in {p["id"] for p in full2["people"]}
    # revoke -> appears in `removed` of a delta
    since = datetime.now(UTC) - timedelta(seconds=1)
    setup["reg"].status = "revoked"
    setup["reg"].updated_at = datetime.now(UTC)
    db_session.flush()
    delta = client.get("/verify/roster", params={"since": since.isoformat()}, headers=setup["gh"]).json()
    assert str(setup["reg"].id) in delta["removed"]


def test_thumbs_for_offline_cache(client, db_session, setup):
    r = client.post("/verify/thumbs", json={"ids": [str(setup["reg"].id)]}, headers=setup["gh"]).json()
    assert len(r) == 1 and r[0]["jpeg_b64"][:4] == "/9j/"  # base64 of a JPEG header


# --- Staff accounts ------------------------------------------------------------------------------------------------
def test_admin_creates_gate_account_and_deactivation_signs_out(client, db_session, setup, outbox):
    r = client.post(
        "/admin/staff", json={"username": "Gate2@Example.com", "name": "Gate Two", "role": "gate"}, headers=setup["ah"]
    )
    assert r.status_code == 201 and r.json()["has_password"] is False
    assert "set-password#" in outbox[-1].get_content()
    # admin can't make admins (super admin only)
    r2 = client.post(
        "/admin/staff",
        json={"username": "a2@example.com", "name": "Second Admin", "role": "admin"},
        headers=setup["ah"],
    )
    assert r2.status_code == 403
    # deactivate the existing gate user: their session stops working
    assert client.post(f"/admin/staff/{setup['gate'].id}/deactivate", headers=setup["ah"]).json()["active"] is False
    assert client.get("/verify/roster", headers=setup["gh"]).status_code == 401
    with pytest.raises(AppError):
        auth.login(db_session, "gate1@example.com", "correct-horse-1")


def test_admin_cannot_deactivate_super_admin(client, db_session, setup):
    sup, sh = staff(db_session, StaffRole.super_admin, "root1")
    r = client.post(f"/admin/staff/{sup.id}/deactivate", headers=setup["ah"])  # plain admin
    assert r.status_code == 403
    other_admin, _ = staff(db_session, StaffRole.admin, "admin2")
    assert client.post(f"/admin/staff/{other_admin.id}/deactivate", headers=setup["ah"]).status_code == 403
    assert client.post(f"/admin/staff/{other_admin.id}/deactivate", headers=sh).status_code == 200  # super admin may
