"""Shared builders for student-registration tests. Fake institutes and people only (rule 11)."""

import io
import re

from PIL import Image
from sqlalchemy import select

from app.models import (
    Event,
    EventInstitute,
    EventInstituteStatus,
    FocalPerson,
    IdType,
    Institute,
    InstituteStatus,
    InstituteType,
    Person,
    StaffRole,
    StaffUser,
)
from app.services import auth, cnic


def jpeg(size=(800, 1000), colour=(120, 140, 160)) -> bytes:
    b = io.BytesIO()
    Image.new("RGB", size, colour).save(b, "JPEG")
    return b.getvalue()


def make_institute(db, short="FUS", domains=("fus.edu.pk",), quota=50, require_email=False, n=1):
    """An approved institute with an active focal person who can sign in. Returns (event_institute, headers)."""
    ev = db.scalars(select(Event).where(Event.code == "GTC27")).one()
    inst = Institute(
        name=f"Fakeland {short} University",
        short_name=short,
        short_code=short,
        type=InstituteType.university,
        city="Islamabad",
        lost_found_address="Dept. of Botany",
        lost_found_phone="0511234567",
        email_domains=list(domains),
        require_institutional_email=require_email,
        status=InstituteStatus.active,
        colour_hex="#1F5F3A",
    )
    person = Person(
        full_name=f"Focal {short}",
        email=f"focal@{short.lower()}.edu.pk",
        id_type=IdType.cnic,
        **cnic.protect(IdType.cnic, f"{n:01d}" * 13),
    )
    user = StaffUser(
        username=f"focal@{short.lower()}.edu.pk",
        name="F",
        email=f"focal@{short.lower()}.edu.pk",
        role=StaffRole.focal_person,
        password_hash=auth.hash_password("correct-horse-1"),
    )
    db.add_all([inst, person, user])
    db.flush()
    user.institute_id = inst.id
    fp = FocalPerson(
        person_id=person.id,
        institute_id=inst.id,
        designation="Lecturer",
        department="Botany",
        official_email=person.email,
        staff_user_id=user.id,
        active=True,
    )
    db.add(fp)
    db.flush()
    ei = EventInstitute(
        event_id=ev.id,
        institute_id=inst.id,
        focal_person_id=fp.id,
        status=EventInstituteStatus.approved,
        applicant_email=person.email,
        seat_quota=quota,
        join_code=f"{short}-7K3P",
    )
    db.add(ei)
    db.flush()
    headers = {"Authorization": f"Bearer {auth.login(db, user.username, 'correct-horse-1')}"}
    return ei, headers


def student_token(client, outbox, email, join_code):
    r = client.post("/registrations/otp/request", json={"email": email, "join_code": join_code})
    assert r.status_code == 204, r.text
    code = re.search(r"\b(\d{6})\b", outbox[-1].get_content()).group(1)
    r = client.post("/registrations/otp/verify", json={"email": email, "code": code})
    assert r.status_code == 200, r.text
    return {"X-Registrant-Token": r.json()["registrant_token"]}


def form(join_code, cnic_no="35202-7654321-1", enrollment="FUS-2023-0001", **kw):
    body = {
        "join_code": join_code,
        "full_name": "Test Student",
        "gender": "female",
        "city": "Islamabad",
        "id_type": "cnic",
        "id_number": cnic_no,
        "mobile": "0300 1234567",
        "enrollment_no": enrollment,
        "department": "Botany",
        "programme": "BS Botany",
        "semester": "6",
        "days": [1, 2, 3],
    }
    body.update(kw)
    return body


def register(client, outbox, ei, email, cnic_no, enrollment, submit=True):
    """Full student flow; returns (registrant headers, registration id)."""
    h = student_token(client, outbox, email, ei.join_code)
    r = client.post("/me/registrations", json=form(ei.join_code, cnic_no, enrollment), headers=h)
    assert r.status_code == 201, r.text
    rid = r.json()["id"]
    assert client.post("/me/photo", headers=h, files={"file": ("p.jpg", jpeg(), "image/jpeg")}).status_code == 204
    r = client.post("/me/student-card", headers=h, files={"file": ("c.jpg", jpeg((1000, 640)), "image/jpeg")})
    assert r.status_code == 204, r.text
    if submit:
        r = client.post("/me/registrations/current/submit", headers=h)
        assert r.status_code == 200, r.text
    return h, rid
