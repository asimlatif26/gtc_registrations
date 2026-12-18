"""Cards and print jobs end to end through the API, rendering with real headless Chrome (skipped if absent)."""

import io
from contextlib import contextmanager

import pytest
from PIL import Image
from sqlalchemy import select

from app.models import Card, Registration
from app.services import card_render, qr
from app.services.keyring import get_keyring
from tests.reg_helpers import make_institute, register

needs_chrome = pytest.mark.skipif(
    not any(__import__("shutil").which(c) for c in card_render.CHROME_CANDIDATES), reason="no Chrome for rendering"
)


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
    yield blobs
    get_settings.cache_clear()


@pytest.fixture
def outbox():
    from app.services import notify

    return notify.OUTBOX


@pytest.fixture
def jobs_use_test_session(client, db_session):
    """Background print jobs normally open their own session; in tests they share the rolled-back one."""
    from app.main import app
    from app.routers.focal import job_session_factory

    @contextmanager
    def same():
        yield db_session

    app.dependency_overrides[job_session_factory] = lambda: same
    yield
    app.dependency_overrides.pop(job_session_factory, None)


def approved_students(client, db_session, outbox, n=2, **inst):
    ei, h = make_institute(db_session, **inst)
    ids = []
    for i in range(1, n + 1):
        _, rid = register(client, outbox, ei, f"s{i}@fus.edu.pk", f"35202-{i}{i}{i}{i}{i}{i}{i}-{i}", f"E-{i}")
        assert client.post(f"/focal/registrations/{rid}/approve", headers=h).status_code == 200
        ids.append(rid)
    return ei, h, ids


# --- Pure rendering rules ------------------------------------------------------------------------------------------
def test_name_fitting():
    assert card_render.fit_name("Ayesha Khan") == 12
    long2 = "Muhammad Abdul Rehman Siddiqui Qureshi"
    assert card_render.fit_name(long2) in card_render.ONE_LINE_SIZES + card_render.TWO_LINE_SIZES
    with pytest.raises(card_render.CardOverflow):
        card_render.fit_name("Syeda " + "Verylongfamilyname " * 6)


def test_organizer_logo_shown_once():
    assert card_render.event_logo_keys("QAU") == ["event-logos/cda.png", "event-logos/hec.png"]
    assert card_render.event_logo_keys("FUS") == ["event-logos/cda.png", "event-logos/hec.png", "event-logos/qau.png"]


def test_template_escapes_text():
    out = card_render.render_template("<b>{{ name }}</b>{{ raw|safe }}", {"name": "<script>", "raw": "<i>x</i>"})
    assert out == "<b>&lt;script&gt;</b><i>x</i>"


# --- Issue + render + print ----------------------------------------------------------------------------------------
@needs_chrome
def test_card_preview_has_valid_qr_without_personal_data(client, db_session, outbox):
    ei, h, ids = approved_students(client, db_session, outbox, n=1)
    r = client.get(f"/focal/registrations/{ids[0]}/card/back.png", headers=h)
    assert r.status_code == 200
    assert Image.open(io.BytesIO(r.content)).size == card_render.CARD_PX
    token = card_render.decode_qr(r.content)
    res = qr.verify(token, get_keyring())
    assert res.verdict == "ok" and res.payload["c"].startswith("GTC27-FUS-00001-")
    assert "Test Student" not in token and "35202" not in token  # QR carries no personal data
    front = client.get(f"/focal/registrations/{ids[0]}/card/front.png", headers=h)
    assert front.status_code == 200


@needs_chrome
def test_print_job_duplex_marks_cards_printed(client, db_session, outbox, jobs_use_test_session):
    ei, h, ids = approved_students(client, db_session, outbox, n=2)
    r = client.post("/focal/print-jobs", json={"layout": "a4_9up_duplex", "selection": "new"}, headers=h)
    assert r.status_code == 202, r.text
    job = client.get(f"/focal/print-jobs/{r.json()['id']}", headers=h).json()
    assert job["status"] == "done", job
    f = client.get(f"/focal/print-jobs/{job['id']}/file", headers=h)
    assert f.content.startswith(b"%PDF") and "attachment" in f.headers["content-disposition"]
    cards = db_session.scalars(select(Card).where(Card.registration_id.in_(ids))).all()
    assert all(c.first_printed_at and c.print_count == 1 for c in cards)
    # nothing new left to print
    again = client.post("/focal/print-jobs", json={"layout": "a4_9up_duplex", "selection": "new"}, headers=h)
    assert again.status_code == 422
    assert client.get("/focal/cards/status", headers=h).json() == {"approved": 2, "printed": 2, "handed_over": 0}


@needs_chrome
def test_issued_card_keeps_its_theme_after_profile_change(client, db_session, outbox):
    ei, h, ids = approved_students(client, db_session, outbox, n=1)
    client.get(f"/focal/registrations/{ids[0]}/card/back.png", headers=h)  # issues v1
    body = {"lost_found_address": "New Block\nRoom 99", "lost_found_phone": "051-0000000", "email_domains": []}
    assert client.patch("/focal/institute", json=body, headers=h).status_code == 200
    card = db_session.scalars(select(Card).where(Card.registration_id == ids[0])).one()
    assert card.theme_snapshot["lost_found_address"] == "Dept. of Botany"  # frozen at issue


def test_alignment_page_needs_no_cards(client, db_session, outbox, jobs_use_test_session):
    ei, h = make_institute(db_session)
    r = client.post("/focal/print-jobs", json={"layout": "alignment"}, headers=h)
    job = client.get(f"/focal/print-jobs/{r.json()['id']}", headers=h).json()
    assert job["status"] == "done" and job["cards"] == 0
    assert client.get(f"/focal/print-jobs/{job['id']}/file", headers=h).content.startswith(b"%PDF")


def test_print_jobs_are_scoped_to_own_institute(client, db_session, outbox, jobs_use_test_session):
    a, ha = make_institute(db_session, short="AAA", domains=("aaa.edu.pk",), n=1)
    b, hb = make_institute(db_session, short="BBB", domains=("bbb.edu.pk",), n=2)
    r = client.post("/focal/print-jobs", json={"layout": "alignment"}, headers=ha)
    assert client.get(f"/focal/print-jobs/{r.json()['id']}", headers=hb).status_code == 404
    assert client.get(f"/focal/print-jobs/{r.json()['id']}/file", headers=hb).status_code == 404


def test_unknown_option_rejected(client, db_session):
    ei, h = make_institute(db_session)
    assert client.post("/focal/print-jobs", json={"layout": "poster"}, headers=h).status_code == 422
    assert client.post("/focal/print-jobs", json={"layout": "alignment", "gutter_mm": 7}, headers=h).status_code == 422


def test_only_approved_students_get_cards(client, db_session, outbox):
    ei, h = make_institute(db_session)
    _, rid = register(client, outbox, ei, "p@fus.edu.pk", "35202-1111111-1", "E-1")  # pending
    assert db_session.get(Registration, rid).status == "submitted"
    r = client.get(f"/focal/registrations/{rid}/card/front.png", headers=h)
    assert r.status_code == 409
