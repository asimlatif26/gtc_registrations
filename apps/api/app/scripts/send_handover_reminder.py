"""Hand-over reminder (15 Jan, REQUIREMENTS.md §7) to focal persons with cards not handed over. Safe to re-run."""

from app.db import SessionLocal
from app.services.digest import send_handover_reminders


def main() -> None:
    with SessionLocal() as db:
        n = send_handover_reminders(db)
        db.commit()
    print(f"sent {n} reminder(s)")


if __name__ == "__main__":
    main()
