"""Local demo data: one approved FAKE institute with a synthetic logo and a focal person who can sign in.
Lets you try student registration and the focal dashboard without going through the application flow.
Refuses to run outside APP_ENV=local. Fake data only (rule 11).

  uv run python -m app.scripts.seed_demo_institute --password 'some-local-password' [--short FUS] [--seats 3]
"""

import argparse
import io
from datetime import UTC, datetime

from PIL import Image, ImageDraw
from sqlalchemy import select

from app.config import get_settings
from app.db import SessionLocal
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
from app.services import auth, cnic, codes, institute_logo, storage


def _logo() -> bytes:
    img = Image.new("RGBA", (800, 800), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse([40, 40, 760, 760], fill=(150, 30, 45, 255))
    d.ellipse([150, 150, 650, 650], fill=(255, 255, 255, 255))
    d.ellipse([260, 260, 540, 540], fill=(150, 30, 45, 255))
    b = io.BytesIO()
    img.save(b, "PNG")
    return institute_logo.process_logo(b.getvalue()).png


def _fake_id(short: str) -> str:
    """Deterministic fake 13-digit number per demo institute (unique, obviously not real: starts with 99)."""
    import hashlib

    return "99" + str(int(hashlib.sha256(short.encode()).hexdigest(), 16))[:11]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--password", required=True)
    ap.add_argument("--short", default="FUS")
    ap.add_argument("--seats", type=int, default=3)
    a = ap.parse_args()
    if get_settings().app_env != "local":
        raise SystemExit("Demo data is for APP_ENV=local only.")
    short = a.short.upper()
    email = f"focal@{short.lower()}.edu.pk"
    with SessionLocal() as db:
        if db.scalars(select(Institute).where(Institute.short_code == short)).first():
            raise SystemExit(f"{short} already exists.")
        ev = db.scalars(select(Event).where(Event.is_active)).one()
        inst = Institute(
            name=f"Fakeland University of Science ({short})",
            short_name=short,
            short_code=short,
            type=InstituteType.university,
            city="Islamabad",
            lost_found_address="Dept. of Botany\nFakeland University of Science\nIslamabad",
            lost_found_phone="051-1234567",
            email_domains=[f"{short.lower()}.edu.pk"],
            require_institutional_email=False,
            status=InstituteStatus.active,
            colour_hex="#96202D",
            logo_key=storage.put("logos", _logo(), "png"),
        )
        person = Person(
            full_name="Demo Focal Person",
            email=email,
            id_type=IdType.cnic,
            **cnic.protect(IdType.cnic, _fake_id(short)),
        )
        user = StaffUser(
            username=email, name="Demo Focal Person", email=email, role=StaffRole.focal_person,
            password_hash=auth.hash_password(a.password), active=True,
        )  # fmt: skip
        db.add_all([inst, person, user])
        db.flush()
        user.institute_id = inst.id
        fp = FocalPerson(
            person_id=person.id, institute_id=inst.id, designation="Lecturer", department="Botany",
            official_email=email, staff_user_id=user.id, active=True,
        )  # fmt: skip
        db.add(fp)
        db.flush()
        ei = EventInstitute(
            event_id=ev.id, institute_id=inst.id, focal_person_id=fp.id, status=EventInstituteStatus.approved,
            applicant_email=email, seat_quota=a.seats, join_code=codes.new_join_code(short),
            join_code_rotated_at=datetime.now(UTC), approved_at=datetime.now(UTC),
        )  # fmt: skip
        db.add(ei)
        db.commit()
        base = get_settings().public_base_url
        print(f"institute {short} with {a.seats} seats")
        print(f"student link  {base}/join/{ei.join_code}")
        print(f"focal login   {base}/institute/login  as {email}")


if __name__ == "__main__":
    main()
