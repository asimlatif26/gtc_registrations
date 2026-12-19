"""Brute-force and enumeration hardening for staff login and email OTP (PLAN.md risks; SECURITY_PRIVACY.md)."""

from datetime import timedelta

import pytest

from app.errors import AppError
from app.models import StaffRole, StaffUser
from app.services import auth


@pytest.fixture(autouse=True)
def _memory_email(monkeypatch):
    from app.config import get_settings
    from app.services import notify

    monkeypatch.setenv("EMAIL_BACKEND", "memory")
    get_settings.cache_clear()
    notify.OUTBOX.clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def clock(monkeypatch):
    """Controllable clock for app.services.auth."""
    now = [auth._now()]
    monkeypatch.setattr(auth, "_now", lambda: now[0])

    def advance(**kw):
        now[0] += timedelta(**kw)

    return advance


@pytest.fixture
def staff(db_session):
    u = StaffUser(
        username="lock@example.com",
        name="Lock Test",
        email="lock@example.com",
        role=StaffRole.admin,
        password_hash=auth.hash_password("correct-horse-1"),
    )
    db_session.add(u)
    db_session.flush()
    return u


def _fail(db, n, pw="wrong-password"):
    for _ in range(n):
        with pytest.raises(AppError):
            auth.login(db, "lock@example.com", pw)


def test_login_locks_after_repeated_failures(db_session, staff, clock):
    _fail(db_session, auth.MAX_FAILED_LOGINS)
    with pytest.raises(AppError) as e:
        auth.login(db_session, "lock@example.com", "correct-horse-1")  # right password, but locked
    assert e.value.code == "LOCKED"
    assert e.value.status == 429
    clock(minutes=auth.LOCKOUT_MINUTES + 1)
    assert auth.login(db_session, "lock@example.com", "correct-horse-1")


def test_success_resets_failure_count(db_session, staff, clock):
    _fail(db_session, auth.MAX_FAILED_LOGINS - 1)
    auth.login(db_session, "lock@example.com", "correct-horse-1")
    _fail(db_session, auth.MAX_FAILED_LOGINS - 1)  # would lock if the counter had not been reset
    assert auth.login(db_session, "lock@example.com", "correct-horse-1")


def test_failed_attempts_survive_the_request(client, db_session, staff):
    """The router does not commit on error; the counter must still be stored."""
    for _ in range(auth.MAX_FAILED_LOGINS):
        r = client.post("/auth/staff/login", json={"username": "lock@example.com", "password": "wrong-password"})
        assert r.status_code == 401
    r = client.post("/auth/staff/login", json={"username": "lock@example.com", "password": "correct-horse-1"})
    assert r.status_code == 429


def test_unknown_user_still_runs_password_hash(db_session, monkeypatch):
    """Same work for unknown and known usernames, so response time does not reveal which accounts exist."""
    calls = []
    real = auth._ph

    class Spy:
        def verify(self, h, p):
            calls.append(1)
            return real.verify(h, p)

    monkeypatch.setattr(auth, "_ph", Spy())
    with pytest.raises(AppError):
        auth.login(db_session, "nobody@example.com", "whatever-123")
    assert calls


def test_otp_requests_capped_per_day(db_session, clock):
    for _ in range(auth.OTP_MAX_PER_DAY):
        auth.request_otp(db_session, "cap@example.com", "institute_application")
        clock(minutes=2)
    with pytest.raises(AppError) as e:
        auth.request_otp(db_session, "cap@example.com", "institute_application")
    assert e.value.status == 429
    clock(hours=24)
    auth.request_otp(db_session, "cap@example.com", "institute_application")


def test_login_response_includes_role(client, db_session, staff):
    """The organizer sign-in page sends focal/desk/gate accounts to their own pages, so it needs the role."""
    r = client.post("/auth/staff/login", json={"username": "lock@example.com", "password": "correct-horse-1"})
    assert r.status_code == 200 and r.json()["role"] == staff.role.value
