"""Security Excel (super admin, password-protected, one download) and the focal students export (no IDs)."""

import io

import msoffcrypto
import openpyxl
import pytest
from sqlalchemy import select

from app.models import AuditLog, StaffRole, StaffUser
from app.services import auth, exports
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
    monkeypatch.setattr(storage, "delete", lambda key: blobs.pop(key))
    notify.OUTBOX.clear()
    yield blobs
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
    return {"Authorization": f"Bearer {auth.login(db, u.username, 'correct-horse-1')}"}


@pytest.fixture
def data(client, db_session, outbox):
    a, ha = make_institute(db_session, short="AAA", domains=("aaa.edu.pk",), n=1)
    b, hb = make_institute(db_session, short="BBB", domains=("bbb.edu.pk",), n=2)
    _, ra = register(client, outbox, a, "sa@aaa.edu.pk", "35202-1111111-1", "A-1")
    _, rb = register(client, outbox, b, "sb@bbb.edu.pk", "35202-2222222-2", "B-1")
    client.post(f"/focal/registrations/{ra}/approve", headers=ha)
    client.post(f"/focal/registrations/{rb}/approve", headers=hb)
    return {"ha": ha, "hb": hb}


def open_encrypted(raw: bytes, password: str):
    f = msoffcrypto.OfficeFile(io.BytesIO(raw))
    f.load_key(password=password)
    out = io.BytesIO()
    f.decrypt(out)
    return openpyxl.load_workbook(out)


def test_security_export_full_ids_password_one_download(client, db_session, data, _local_services):
    sh = staff(db_session, StaffRole.super_admin, "root")
    r = client.post("/admin/exports/security", headers=sh).json()
    assert r["rows"] == 2 and len(r["password"]) == 19
    raw = client.get(f"/admin/exports/security/{r['id']}", headers=sh).content
    with pytest.raises(Exception):  # noqa: B017 - not readable without the password
        openpyxl.load_workbook(io.BytesIO(raw))
    wb = open_encrypted(raw, r["password"])
    ws = wb["Attendees"]
    assert [c.value for c in ws[1]] == exports.SECURITY_COLUMNS
    ids = {row[3].value for row in ws.iter_rows(min_row=2)}
    assert ids == {"3520211111111", "3520222222222"}  # the only place full IDs leave the system (rule 8)
    assert [c.value for c in wb["Institutes"][1]] == ["Institute", "Focal Person", "Phone", "Seats", "Approved"]
    # one download only, file removed from storage
    assert client.get(f"/admin/exports/security/{r['id']}", headers=sh).status_code == 404
    assert not any(k.startswith("exports/") for k in _local_services)
    # password never stored; export + download audit-logged
    logs = db_session.scalars(select(AuditLog).where(AuditLog.action.like("export.security%"))).all()
    assert {log.action for log in logs} == {"export.security_xlsx", "export.security_download"}
    assert all(r["password"] not in str(log.data) for log in logs)


def test_security_export_super_admin_only(client, db_session, data):
    ah = staff(db_session, StaffRole.admin, "plainadmin")
    assert client.post("/admin/exports/security", headers=ah).status_code == 403
    assert client.post("/admin/exports/security", headers=data["ha"]).status_code == 403


def test_focal_students_export_has_no_ids_and_only_own(client, db_session, data):
    r = client.get("/focal/exports/students.xlsx", headers=data["ha"])
    assert r.status_code == 200 and "GTC27_AAA_students.xlsx" in r.headers["content-disposition"]
    ws = openpyxl.load_workbook(io.BytesIO(r.content))["Students"]
    rows = [[c.value for c in row] for row in ws.iter_rows(min_row=2)]
    emails = {row[3] for row in rows}
    assert "sa@aaa.edu.pk" in emails and "sb@bbb.edu.pk" not in emails
    flat = str(rows)
    assert "1111111" not in flat and "CNIC" not in str([c.value for c in ws[1]])


def test_spreadsheet_formula_injection_is_neutralised(client, db_session, outbox):
    """A student's own text must never become a live formula in an export."""
    import zipfile

    from app.models import Registration

    ei, h = make_institute(db_session, short="INJ", domains=("inj.edu.pk",), n=3)
    _, rid = register(client, outbox, ei, "x@inj.edu.pk", "35202-3333333-3", "I-1")
    reg = db_session.get(Registration, rid)
    reg.department = '=HYPERLINK("http://evil.example","click")'
    reg.extra = {"programme": "+1+cmd|' /C calc'!A0", "semester": "@SUM(1)"}
    db_session.flush()
    client.post(f"/focal/registrations/{rid}/approve", headers=h)
    raw = client.get("/focal/exports/students.xlsx", headers=h).content
    sheet_xml = zipfile.ZipFile(io.BytesIO(raw)).read("xl/worksheets/sheet1.xml").decode()
    assert "<f>" not in sheet_xml  # no formula elements at all
    ws = openpyxl.load_workbook(io.BytesIO(raw))["Students"]
    row = [c for c in ws[2]]
    assert all(c.data_type != "f" for c in row)
    assert row[6].value.startswith("=HYPERLINK")  # kept verbatim, as text
