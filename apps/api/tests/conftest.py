"""Test fixtures. DB tests use real PostgreSQL (TEST_DATABASE_URL) because seat locking relies on SELECT ... FOR UPDATE.

Each test using `db_session` runs inside a transaction that is rolled back, so tests don't see each other's rows.
"""

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

API_DIR = Path(__file__).resolve().parents[1]
TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL", "postgresql+psycopg://gtc:gtc@localhost:5432/gtc_test")


@pytest.fixture(scope="session")
def db_engine():
    engine = create_engine(TEST_DATABASE_URL)
    try:
        engine.connect().close()
    except Exception as exc:  # noqa: BLE001
        msg = f"test database not reachable ({type(exc).__name__}); start infra/docker-compose.yml"
        if os.environ.get("REQUIRE_TEST_DB") == "1":  # set by scripts/check.sh and CI: never pass by skipping
            pytest.fail(msg, pytrace=False)
        pytest.skip(msg)
    cfg = Config(str(API_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(API_DIR / "alembic"))
    cfg.attributes["database_url"] = TEST_DATABASE_URL
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    yield engine
    engine.dispose()


@pytest.fixture
def db_session(db_engine) -> Iterator[Session]:
    connection = db_engine.connect()
    transaction = connection.begin()
    # Same session settings as the app (app/db.py: autoflush=False), so tests can't hide missing flushes.
    session = Session(
        bind=connection, join_transaction_mode="create_savepoint", autoflush=False, expire_on_commit=False
    )
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture
def client(db_session, tmp_path, monkeypatch):
    """API client bound to the rolled-back test session, with a throwaway signing key."""
    from fastapi.testclient import TestClient

    from app.config import get_settings
    from app.db import get_db
    from app.main import app
    from app.services.keyring import get_keyring
    from app.services.signing_keys import generate_key_files

    generate_key_files("gtcunit", tmp_path)
    monkeypatch.setenv("QR_SIGNING_KID", "gtcunit")
    monkeypatch.setenv("QR_SIGNING_KEY_PATH", str(tmp_path / "gtcunit.ed25519"))
    monkeypatch.setenv("QR_PUBLIC_KEYS_DIR", str(tmp_path))
    get_settings.cache_clear()
    get_keyring.cache_clear()
    app.dependency_overrides[get_db] = lambda: db_session
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
    get_settings.cache_clear()
    get_keyring.cache_clear()


@pytest.fixture(autouse=True)
def _no_gate_date_override(monkeypatch):
    """A developer's .env may set GATE_TODAY_OVERRIDE for demos; tests always use the real date."""
    monkeypatch.setenv("GATE_TODAY_OVERRIDE", "")
    from app.config import get_settings

    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
