"""Verification against the database (QR_SPEC.md §4, §4a, §7 test cases) and the public verify page."""

import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import select

from app.models import EntrySlip, Event, EventInstituteStatus, Registration, StaffRole, StaffUser
from app.services import auth, cards, qr, signing_keys, slips, verification
from app.services.signing_keys import b64url, b64url_decode
from tests.reg_helpers import make_institute, register

DAY1 = datetime(2027, 1, 19, 6, 0, tzinfo=UTC)  # 11:00 PKT on 19 Jan
DAY3 = datetime(2027, 1, 21, 6, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _local_services(monkeypatch):
    from app.config import get_settings
    from app.services import notify, ratelimit, storage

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
    monkeypatch.setattr(ratelimit, "hit", lambda *a, **k: None)  # tested separately below
    notify.OUTBOX.clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def outbox():
    from app.services import notify

    return notify.OUTBOX


@pytest.fixture
def student(client, db_session, outbox):
    """An approved student attending 19 Jan only, with an issued card."""
    ei, h = make_institute(db_session)
    hs, rid = register(client, outbox, ei, "s@x.edu.pk", "35202-1111111-1", "E-1")
    reg = db_session.get(Registration, rid)
    reg.days = 0b001
    db_session.flush()
    assert client.post(f"/focal/registrations/{rid}/approve", headers=h).status_code == 200
    card = cards.ensure(db_session, reg)
    return ei, reg, card


def flip(token: str, part: int) -> str:
    parts = token.split(".")
    raw = bytearray(b64url_decode(parts[part]))
    raw[len(raw) // 2] ^= 0x01
    parts[part] = b64url(bytes(raw))
    return ".".join(parts)


def check(db, token, now=DAY1):
    return verification.verify_token(db, token, check_day=True, now=now).result


# --- QR_SPEC §7 cases ----------------------------------------------------------------------------------------------
def test_valid_card(db_session, student):
    _, reg, card = student
    res = verification.verify_token(db_session, card.token, check_day=True, now=DAY1)
    assert res.result == "valid" and res.colour == "green" and res.registration.id == reg.id


def test_tampered_tokens_are_invalid(db_session, student):
    _, _, card = student
    assert check(db_session, flip(card.token, 1)) == "invalid"  # payload byte
    assert check(db_session, flip(card.token, 2)) == "invalid"  # signature byte
    assert check(db_session, "hello world") == "invalid"
    assert check(db_session, "") == "invalid"


def test_unknown_key_is_invalid(db_session, student, tmp_path):
    _, reg, card = student
    signing_keys.generate_key_files("gtcrogue", tmp_path)
    rogue = signing_keys.load_signer("gtcrogue", tmp_path / "gtcrogue.ed25519", strict_permissions=False)
    fake = qr.sign_card(
        rogue, token_id=card.token_id, attendee_code=reg.attendee_code, version=1, category="ST",
        institute="FUS", days=7, issued_at=DAY1, expires_at=datetime(2027, 1, 22, tzinfo=UTC),
    )  # fmt: skip
    assert check(db_session, fake) == "invalid"


def test_expired(db_session, student):
    _, _, card = student
    assert check(db_session, card.token, now=datetime(2027, 1, 23, tzinfo=UTC)) == "expired"


def test_revoked_and_withdrawn(db_session, student):
    _, reg, card = student
    reg.status = "revoked"
    db_session.flush()
    res = verification.verify_token(db_session, card.token, check_day=True, now=DAY1)
    assert res.result == "revoked" and res.colour == "red"


def test_superseded_card_is_replaced(db_session, student):
    _, reg, card = student
    cards.issue(db_session, reg)  # v2
    assert check(db_session, card.token) == "replaced"
    assert check(db_session, cards.current(db_session, reg.id).token) == "valid"


def test_wrong_day_is_amber(db_session, student):
    _, _, card = student
    res = verification.verify_token(db_session, card.token, check_day=True, now=DAY3)
    assert res.result == "not_today" and res.colour == "amber"
    assert verification.verify_token(db_session, card.token, check_day=False, now=DAY3).result == "valid"


def test_suspended_institute(db_session, student):
    ei, _, card = student
    ei.status = EventInstituteStatus.suspended
    db_session.flush()
    assert check(db_session, card.token) == "inactive"


# --- Slips ---------------------------------------------------------------------------------------------------------
@pytest.fixture
def admin(db_session):
    u = StaffUser(
        username="a@example.com",
        name="A",
        email="a@example.com",
        role=StaffRole.admin,
        password_hash=auth.hash_password("correct-horse-1"),
    )
    db_session.add(u)
    db_session.flush()
    return u


def test_slip_states(db_session, student, admin):
    _, reg, _ = student
    slips.generate(db_session, admin, 2)
    s1, s2 = db_session.scalars(select(EntrySlip).order_by(EntrySlip.serial)).all()
    assert check(db_session, s1.token) == "slip_unbound"
    s1.status, s1.registration_id, s1.valid_days = "bound", reg.id, 0b100  # 21 Jan only
    s2.status = "voided"
    db_session.flush()
    assert check(db_session, s1.token, now=DAY3) == "valid"
    assert check(db_session, s1.token, now=DAY1) == "not_today"
    assert check(db_session, s2.token) == "slip_voided"


# --- Attendee codes ------------------------------------------------------------------------------------------------
def test_code_lookup_checks_character_first(db_session, student):
    _, reg, _ = student
    assert verification.verify_code(db_session, reg.attendee_code.lower(), check_day=False).result == "valid"
    typo = reg.attendee_code[:-1] + ("A" if reg.attendee_code[-1] != "A" else "B")
    assert verification.verify_code(db_session, typo, check_day=False).result == "invalid"
    assert verification.verify_code(db_session, "GTC27-FUS-99999-" + "0", check_day=False).result == "invalid"


# --- Public page ---------------------------------------------------------------------------------------------------
def test_public_verify_shows_institute_but_no_personal_data(client, db_session, student):
    _, reg, card = student
    r = client.post("/public/verify", json={"token": card.token})
    body = r.json()
    assert r.status_code == 200 and body["result"] == "valid"
    assert body["institute"]["short_name"] == "FUS" and body["category"] == "Student" and body["days"] == ["19 Jan"]
    text = r.text
    for leak in ("Test Student", "s@x.edu.pk", "1111", "BS Botany", "E-1", reg.attendee_code):
        assert leak not in text


def test_public_verify_same_shape_for_revoked_and_unknown(client, db_session, student):
    _, reg, card = student
    reg.status = "revoked"
    db_session.flush()
    revoked = client.post("/public/verify", json={"token": card.token}).json()
    unknown = client.post("/public/verify", json={"code": "GTC27-ABC-00001-0"}).json()
    assert set(revoked) == set(unknown)
    assert revoked["result"] == "not_valid" and revoked["institute"] is None
    assert unknown["result"] == "invalid"


def test_public_verify_needs_exactly_one_input(client):
    assert client.post("/public/verify", json={}).status_code == 422
    assert client.post("/public/verify", json={"token": "x", "code": "y"}).status_code == 422


def test_public_logo_by_short_code(client, db_session, student):
    assert client.get("/public/institutes/NOPE/logo.png").status_code == 404


# --- Rate limit (real Redis) ---------------------------------------------------------------------------------------
def test_rate_limit_counts_per_ident():
    import importlib

    from app.errors import AppError
    from app.services import ratelimit

    importlib.reload(ratelimit)  # undo the autouse monkeypatch for this test
    try:
        ratelimit._client().ping()
    except Exception:  # noqa: BLE001
        pytest.skip("Redis not running")
    ident = uuid.uuid4().hex
    for _ in range(3):
        ratelimit.hit("test", ident, limit=3, window_s=60)
    with pytest.raises(AppError) as e:
        ratelimit.hit("test", ident, limit=3, window_s=60)
    assert e.value.status == 429
    ratelimit.hit("test", uuid.uuid4().hex, limit=3, window_s=60)  # another IP unaffected


def test_event_seed_dates():
    """Guard for the day arithmetic above: the seeded event runs 19-21 Jan 2027."""
    from datetime import date

    ev = Event(starts_on=date(2027, 1, 19), ends_on=date(2027, 1, 21))
    assert verification.event_day_index(ev, date(2027, 1, 19)) == 0
    assert verification.event_day_index(ev, date(2027, 1, 21)) == 2
    assert verification.event_day_index(ev, date(2027, 1, 22)) is None


def test_gate_today_override_is_local_only(monkeypatch):
    from datetime import date

    from app.config import get_settings
    from app.services import verification

    s = get_settings()
    monkeypatch.setattr(s, "gate_today_override", date(2027, 1, 19))
    monkeypatch.setattr(s, "app_env", "local")
    assert verification.today_pkt() == date(2027, 1, 19)
    monkeypatch.setattr(s, "app_env", "production")
    assert verification.today_pkt() != date(2027, 1, 19)
