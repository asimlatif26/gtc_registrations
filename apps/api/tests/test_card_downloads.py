"""Cards issued at approval; card images as JPEG for focal persons (own institute) and admins (any)."""

import io
import zipfile
from contextlib import contextmanager

import pytest
from PIL import Image
from sqlalchemy import select

from app.models import AuditLog, Card, Registration, StaffRole, StaffUser
from app.services import auth, card_render, cards, print_layouts
from tests.reg_helpers import make_institute, register


def _png(colour) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", print_layouts.CARD_PX, colour).save(buf, "PNG", dpi=(300, 300))
    return buf.getvalue()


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
    # no Chrome needed: fixed front/back images
    monkeypatch.setattr(
        card_render, "render", lambda snap, token: card_render.RenderedCard(_png("white"), _png("green"))
    )
    notify.OUTBOX.clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def outbox():
    from app.services import notify

    return notify.OUTBOX


@pytest.fixture
def jobs_use_test_session(client, db_session):
    from app.main import app
    from app.routers.focal import job_session_factory

    @contextmanager
    def same():
        yield db_session

    app.dependency_overrides[job_session_factory] = lambda: same
    yield
    app.dependency_overrides.pop(job_session_factory, None)


def admin_headers(db, role=StaffRole.admin, name="boss"):
    u = StaffUser(
        username=f"{name}@example.com",
        name=name,
        email=f"{name}@example.com",
        role=role,
        password_hash=auth.hash_password("correct-horse-1"),
    )
    db.add(u)
    db.flush()
    return {"Authorization": f"Bearer {auth.login(db, u.username, 'correct-horse-1')}"}


@pytest.fixture
def ctx(client, db_session, outbox):
    ei, h = make_institute(db_session, short="AAA", domains=("aaa.edu.pk",), quota=3)
    _, rid = register(client, outbox, ei, "s1@aaa.edu.pk", "35202-1111111-1", "A-1")
    _, pending = register(client, outbox, ei, "s2@aaa.edu.pk", "35202-2222222-2", "A-2")
    assert client.post(f"/focal/registrations/{rid}/approve", headers=h).status_code == 200
    other, oh = make_institute(db_session, short="BBB", domains=("bbb.edu.pk",), n=2)
    return {"ei": ei, "h": h, "rid": rid, "pending": pending, "oh": oh}


def test_card_is_issued_at_approval(db_session, ctx):
    card = cards.current(db_session, ctx["rid"])
    assert card is not None and card.version == 1 and card.token.startswith("GTC1.")
    assert card.first_printed_at is None  # issued, not printed
    assert cards.current(db_session, ctx["pending"]) is None


def test_bulk_and_admin_approval_issue_cards(client, db_session, ctx, outbox):
    _, r3 = register(client, outbox, ctx["ei"], "s3@aaa.edu.pk", "35202-3333333-3", "A-3")
    client.post("/focal/registrations/bulk-approve", json={"ids": [ctx["pending"]]}, headers=ctx["h"])
    assert cards.current(db_session, ctx["pending"]) is not None
    assert client.post(f"/admin/registrations/{r3}/approve", headers=admin_headers(db_session)).status_code == 200
    assert cards.current(db_session, r3) is not None


def test_focal_downloads_own_card_as_jpeg(client, db_session, ctx):
    r = client.get(f"/focal/registrations/{ctx['rid']}/card/front.jpg", headers=ctx["h"])
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"
    assert r.content[:2] == b"\xff\xd8"
    assert "attachment" in r.headers["content-disposition"] and r.headers["cache-control"] == "private, no-store"
    im = Image.open(io.BytesIO(r.content))
    assert im.size == print_layouts.CARD_PX and round(im.info["dpi"][0]) == 300


def test_card_zip_has_front_and_back(client, db_session, ctx):
    r = client.get(f"/focal/registrations/{ctx['rid']}/card.zip", headers=ctx["h"])
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
    names = zipfile.ZipFile(io.BytesIO(r.content)).namelist()
    code = db_session.get(Registration, ctx["rid"]).attendee_code
    assert names == [f"{code}_Test_Student_front.jpg", f"{code}_Test_Student_back.jpg"]


def test_focal_cannot_download_other_institutes_card(client, ctx):
    assert client.get(f"/focal/registrations/{ctx['rid']}/card/front.jpg", headers=ctx["oh"]).status_code == 404
    assert client.get(f"/focal/registrations/{ctx['rid']}/card.zip", headers=ctx["oh"]).status_code == 404


def test_pending_registration_has_no_card_file(client, db_session, ctx):
    r = client.get(f"/focal/registrations/{ctx['pending']}/card.zip", headers=ctx["h"])
    assert r.status_code == 409
    ah = admin_headers(db_session)
    assert client.get(f"/admin/registrations/{ctx['pending']}/card/back.jpg", headers=ah).status_code == 409


def test_admin_downloads_any_card_focal_cannot_use_admin_route(client, db_session, ctx):
    ah = admin_headers(db_session)
    r = client.get(f"/admin/registrations/{ctx['rid']}/card/back.jpg", headers=ah)
    assert r.status_code == 200 and r.content[:2] == b"\xff\xd8"
    assert client.get(f"/admin/registrations/{ctx['rid']}/card.zip", headers=ah).status_code == 200
    assert client.get(f"/admin/registrations/{ctx['rid']}/card.zip", headers=ctx["h"]).status_code == 403
    assert client.get(f"/admin/registrations/{ctx['rid']}/card/side.jpg", headers=ah).status_code == 404


def test_download_counts_as_printing_and_is_audited(client, db_session, ctx):
    client.get(f"/focal/registrations/{ctx['rid']}/card.zip", headers=ctx["h"])
    card = db_session.scalars(select(Card).where(Card.registration_id == ctx["rid"])).one()
    db_session.refresh(card)
    assert card.first_printed_at is not None and card.print_count == 1
    log = db_session.scalars(select(AuditLog).where(AuditLog.action == "card.download")).one()
    assert log.data["format"] == "zip"
    # the on-screen preview (PNG) is not a download
    client.get(f"/focal/registrations/{ctx['rid']}/card/front.png", headers=ctx["h"])
    db_session.refresh(card)
    assert card.print_count == 1


def test_jpeg_zip_print_job(client, db_session, ctx, jobs_use_test_session):
    r = client.post(
        "/focal/print-jobs", json={"layout": "jpeg_zip", "selection": "selected", "ids": [ctx["rid"]]}, headers=ctx["h"]
    )
    assert r.status_code == 202
    job = client.get(f"/focal/print-jobs/{r.json()['id']}", headers=ctx["h"]).json()
    assert job["status"] == "done" and job["file_name"].endswith(".zip")
    raw = client.get(f"/focal/print-jobs/{job['id']}/file", headers=ctx["h"]).content
    z = zipfile.ZipFile(io.BytesIO(raw))
    assert all(n.endswith(".jpg") for n in z.namelist()) and len(z.namelist()) == 2
    assert z.read(z.namelist()[0])[:2] == b"\xff\xd8"


def test_card_problem_never_blocks_approval(client, db_session, outbox, monkeypatch):
    from app.errors import AppError

    def boom(*a, **k):
        raise card_render.CardOverflow("name")

    ei, h = make_institute(db_session, short="CCC", domains=("ccc.edu.pk",))
    _, rid = register(client, outbox, ei, "s@ccc.edu.pk", "35202-4444444-4", "C-1")
    monkeypatch.setattr(cards, "issue", boom)
    assert client.post(f"/focal/registrations/{rid}/approve", headers=h).status_code == 200
    assert cards.current(db_session, rid) is None  # issued later, on first preview/print/download
    assert issubclass(card_render.CardOverflow, AppError)
