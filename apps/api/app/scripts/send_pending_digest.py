"""Send today's pending-review digest to every focal person with students waiting. Safe to run more than once a day."""

from app.db import SessionLocal
from app.services.digest import send_pending_digests


def main() -> None:
    with SessionLocal() as db:
        n = send_pending_digests(db)
        db.commit()
    print(f"sent {n} digest(s)")


if __name__ == "__main__":
    main()
