"""Create (or reset) an admin login.

    uv run python -m app.scripts.create_admin --username admin@example.com --name "Admin" [--super]

Prompts for the password so it never appears in shell history.
"""

import argparse
import getpass

from sqlalchemy import select

from app.db import SessionLocal
from app.models import StaffRole, StaffUser
from app.services.auth import hash_password


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--username", required=True)
    p.add_argument("--name", required=True)
    p.add_argument("--super", action="store_true", help="super_admin (security Excel access)")
    a = p.parse_args()
    pw = getpass.getpass("Password (10+ characters): ")
    if pw != getpass.getpass("Repeat: "):
        raise SystemExit("Passwords differ.")
    role = StaffRole.super_admin if a.super else StaffRole.admin
    with SessionLocal() as db:
        user = db.scalars(select(StaffUser).where(StaffUser.username == a.username)).first()
        if user is None:
            user = StaffUser(username=a.username, email=a.username, name=a.name, role=role)
            db.add(user)
        user.name, user.role, user.active, user.password_hash = a.name, role, True, hash_password(pw)
        db.commit()
    print(f"{role.value} {a.username} ready.")


if __name__ == "__main__":
    main()
