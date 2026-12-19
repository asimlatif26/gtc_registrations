"""Hand-over (tick + scan), focal person's own card, admin approve/re-issue/revoke, re-issue requests, paper slips,
hand-over reminder and report."""

from datetime import UTC, datetime

import pytest
from sqlalchemy import select

from app.models import Card, Category, EntrySlip, Registration, StaffRole, StaffUser
from app.services import auth, cards, qr, seats
from app.services.digest import send_handover_reminders
from app.services.keyring import get_keyring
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
def admin_h(client, db_session):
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


def approved(client, db_session, outbox, ei, h, n, start=1):
    ids = []
    for i in range(start, start + n):
        _, rid = register(client, outbox, ei, f"s{i}@x.edu.pk", f"35202-{i}{i}{i}{i}{i}{i}{i}-{i}", f"E-{i}")
        assert client.post(f"/focal/registrations/{rid}/approve", headers=h).status_code == 200
        ids.append(rid)
    return ids


def printed_card(db_session, rid) -> Card:
    card = cards.ensure(db_session, db_session.get(Registration, rid))
    card.first_printed_at = datetime.now(UTC)
    db_session.flush()
    return card


# --- Focal person's own card ---------------------------------------------------------------------------------------
def test_focal_person_gets_own_card_without_a_seat(client, db_session, outbox):
    ei, h = make_institute(db_session, quota=1)
    client.get("/focal/overview", headers=h)  # backfills the FP registration
    fp_reg = db_session.scalars(
        select(Registration).join(Category).where(Registration.event_institute_id == ei.id, Category.code == "FP")
    ).one()
    assert fp_reg.status == "approved" and fp_reg.attendee_code.startswith("GTC27-FUS-")
    assert seats.seats_used(db_session, ei.id) == 0  # G3: no seat
    client.get("/focal/overview", headers=h)  # idempotent
    assert db_session.scalars(select(Registration).where(Registration.person_id == fp_reg.person_id)).all() == [fp_reg]
    r = client.post(f"/focal/registrations/{fp_reg.id}/revoke", json={"reason": "mistake"}, headers=h)
    assert r.status_code == 403  # only organizers change the focal person's registration
    # the one seat is still free for a student
    assert len(approved(client, db_session, outbox, ei, h, 1)) == 1


# --- Hand-over -----------------------------------------------------------------------------------------------------
def test_tick_requires_printed_card_and_can_be_undone(client, db_session, outbox):
    ei, h = make_institute(db_session)
    a, b = approved(client, db_session, outbox, ei, h, 2)
    printed_card(db_session, a)
    r = client.post("/focal/handovers", json={"ids": [a, b]}, headers=h).json()
    assert r["handed_over"] == [a] and r["skipped"] == [{"id": b, "reason": "not_printed"}]
    pend = client.get("/focal/handovers/pending", headers=h).json()
    assert [x["id"] for x in pend["not_printed"]] == [b] and pend["printed_not_handed_over"] == []
    assert db_session.get(Registration, a).handed_over_method == "focal_tick"
    assert client.post(f"/focal/handovers/{a}/undo", headers=h).status_code == 204
    assert db_session.get(Registration, a).handed_over_at is None


def test_scan_handover_checks_version_institute_and_type(client, db_session, outbox, admin_h):
    ei, h = make_institute(db_session)
    (a,) = approved(client, db_session, outbox, ei, h, 1)
    card = printed_card(db_session, a)
    r = client.post("/focal/handovers", json={"token": card.token}, headers=h)
    assert r.status_code == 200 and r.json()["attendee_code"] == db_session.get(Registration, a).attendee_code
    assert db_session.get(Registration, a).handed_over_method == "focal_scan"
    again = client.post("/focal/handovers", json={"token": card.token}, headers=h)
    assert again.status_code == 409
    # re-issue: the old card in hand is now rejected, hand-over is required again
    client.post(f"/admin/registrations/{a}/reissue", json={"reason": "Name spelling"}, headers=admin_h)
    old = client.post("/focal/handovers", json={"token": card.token}, headers=h)
    assert old.status_code == 422 and old.json()["error"]["fields"]["token"] == "old_version"
    assert (
        client.post("/focal/handovers", json={"token": "hello"}, headers=h).json()["error"]["fields"]["token"]
        == "not_ours"
    )


def test_scan_rejects_other_institute_and_slips(client, db_session, outbox, admin_h):
    a, ha = make_institute(db_session, short="AAA", domains=("aaa.edu.pk",), n=1)
    b, hb = make_institute(db_session, short="BBB", domains=("bbb.edu.pk",), n=2)
    (rid,) = approved(client, db_session, outbox, b, hb, 1)
    card = printed_card(db_session, rid)
    r = client.post("/focal/handovers", json={"token": card.token}, headers=ha)
    assert r.json()["error"]["fields"]["token"] == "other_institute"
    client.post("/admin/slips/generate", json={"count": 1}, headers=admin_h)
    slip = db_session.scalars(select(EntrySlip)).first()
    r = client.post("/focal/handovers", json={"token": slip.token}, headers=ha)
    assert r.json()["error"]["fields"]["token"] == "slip"


# --- Admin actions -------------------------------------------------------------------------------------------------
def test_admin_approves_on_behalf_within_seats(client, db_session, outbox, admin_h):
    ei, h = make_institute(db_session, quota=1)
    _, a = register(client, outbox, ei, "a@x.edu.pk", "35202-1111111-1", "E-1")
    _, b = register(client, outbox, ei, "b@x.edu.pk", "35202-2222222-2", "E-2")
    r = client.post(f"/admin/registrations/{a}/approve", headers=admin_h)
    assert r.status_code == 200 and db_session.get(Registration, a).approval_route == "admin"
    assert client.post(f"/admin/registrations/{b}/approve", headers=admin_h).json()["error"]["code"] == "NO_SEATS_LEFT"
    assert "approved by the organizers" in outbox[-1]["Subject"]


def test_reissue_supersedes_and_print_selection_finds_it(client, db_session, outbox, admin_h):
    ei, h = make_institute(db_session)
    (a,) = approved(client, db_session, outbox, ei, h, 1)
    v1 = printed_card(db_session, a)
    assert (
        client.post(
            f"/focal/registrations/{a}/reissue-request", json={"reason": "Wrong spelling"}, headers=h
        ).status_code
        == 204
    )
    reqs = client.get("/admin/reissue-requests", headers=admin_h).json()
    assert [x["id"] for x in reqs] == [a] and reqs[0]["reissue_request_reason"] == "Wrong spelling"
    r = client.post(f"/admin/registrations/{a}/reissue", json={"reason": "Wrong spelling"}, headers=admin_h)
    assert r.json()["card_version"] == 2
    db_session.refresh(v1)
    assert v1.superseded_at is not None
    v2 = cards.current(db_session, a)
    assert v2.version == 2 and qr.verify(v2.token, get_keyring()).payload["v"] == 2
    assert client.get("/admin/reissue-requests", headers=admin_h).json() == []
    assert "re-issued" in outbox[-1]["Subject"]


def test_admin_revoke_frees_seat_for_waitlist(client, db_session, outbox, admin_h):
    ei, h = make_institute(db_session, quota=1)
    (a,) = approved(client, db_session, outbox, ei, h, 1)
    _, b = register(client, outbox, ei, "w@x.edu.pk", "35202-9999999-9", "E-9")
    client.post(f"/focal/registrations/{b}/waitlist", headers=h)
    assert (
        client.post(f"/admin/registrations/{a}/revoke", json={"reason": "Lost card"}, headers=admin_h).status_code
        == 200
    )
    assert db_session.get(Registration, b).status == "submitted"


def test_admin_search_masks_id_and_is_audited(client, db_session, outbox, admin_h):
    from app.models import AuditLog

    ei, h = make_institute(db_session)
    approved(client, db_session, outbox, ei, h, 1)
    rows = client.get("/admin/registrations?q=Test", headers=admin_h).json()
    assert rows and "1111111" not in str(rows) and rows[0]["id_masked"].endswith("111-1")
    assert db_session.scalars(select(AuditLog).where(AuditLog.action == "registration.search")).first()
    assert client.get("/admin/registrations", headers=h).status_code == 403


def test_admin_lists_all_registrations_with_filters_and_paging(client, db_session, outbox, admin_h):
    ei, h = make_institute(db_session)
    approved(client, db_session, outbox, ei, h, 3)
    everyone = client.get("/admin/registrations", headers=admin_h).json()
    assert len(everyone) >= 3
    mine = client.get(f"/admin/registrations?institute={ei.id}&status=approved", headers=admin_h).json()
    assert len(mine) == 3 and all(r["status"] == "approved" for r in mine)
    page1 = client.get(f"/admin/registrations?institute={ei.id}&limit=2", headers=admin_h).json()
    page2 = client.get(f"/admin/registrations?institute={ei.id}&limit=2&offset=2", headers=admin_h).json()
    assert len(page1) == 2 and len(page2) == 1
    assert {r["id"] for r in page1 + page2} == {r["id"] for r in mine}
    assert client.get("/admin/registrations?limit=0", headers=admin_h).status_code == 422


# --- Paper slips ---------------------------------------------------------------------------------------------------
def test_slips_generate_print_and_void(client, db_session, admin_h):
    assert client.post("/admin/slips/generate", json={"count": 5}, headers=admin_h).json() == {
        "from": "S-0001",
        "to": "S-0005",
        "count": 5,
    }
    assert client.post("/admin/slips/generate", json={"count": 2}, headers=admin_h).json()["from"] == "S-0006"
    s = db_session.scalars(select(EntrySlip).where(EntrySlip.serial == "S-0003")).one()
    res = qr.verify(s.token, get_keyring())
    assert res.verdict == "ok" and res.tag == "GTS1" and set(res.payload) == {"k", "t", "n", "x"}  # no person
    pdf = client.get("/admin/slips/pdf?first=S-0001&last=S-0005", headers=admin_h)
    assert pdf.content.startswith(b"%PDF")
    assert client.post(
        "/admin/slips/void", json={"all_blank": True, "reason": "After event"}, headers=admin_h
    ).json() == {"voided": 7}
    assert client.get("/admin/slips", headers=admin_h).json()["voided"] == 7


def test_slip_pdf_page_count(db_session, client, admin_h):
    import re

    client.post("/admin/slips/generate", json={"count": 5}, headers=admin_h)
    pdf = client.get("/admin/slips/pdf?first=S-0001&last=S-0005", headers=admin_h).content
    assert len(re.findall(rb"/Type\s*/Page[^s]", pdf)) == 2  # 4 per A4


# --- Reminder and report -------------------------------------------------------------------------------------------
def test_handover_reminder_and_report(client, db_session, outbox, admin_h):
    ei, h = make_institute(db_session)
    a, b = approved(client, db_session, outbox, ei, h, 2)
    printed_card(db_session, a)
    client.post("/focal/handovers", json={"ids": [a]}, headers=h)
    outbox.clear()
    assert send_handover_reminders(db_session) == 1
    assert "1 card(s) not handed over" in outbox[-1]["Subject"]
    assert send_handover_reminders(db_session) == 0
    rep = client.get("/admin/reports/handover", headers=admin_h).json()
    row = next(r for r in rep if r["short_name"] == "FUS")
    assert (row["approved"], row["printed"], row["handed_over"]) == (2, 1, 1)
