"""Load the institute picker list from a CSV with columns: name,city,type[,hec_recognised].

    uv run python -m app.scripts.load_institute_catalog path/to/institutes.csv

type is one of university, college, research_institute, other. Existing names are updated, not duplicated.
The real HEC-recognised list is still to be supplied by the organizers (PLAN.md Phase 0).
"""

import csv
import sys

from sqlalchemy.dialects.postgresql import insert

from app.db import SessionLocal
from app.models import InstituteCatalog, InstituteType


def main(path: str) -> None:
    with open(path, newline="", encoding="utf-8") as f:
        rows = [
            {
                "name": " ".join(r["name"].split()),
                "city": (r.get("city") or "").strip() or None,
                "type": InstituteType((r.get("type") or "university").strip()),
                "hec_recognised": (r.get("hec_recognised") or "true").strip().lower() in ("1", "true", "yes"),
            }
            for r in csv.DictReader(f)
            if r.get("name", "").strip()
        ]
    with SessionLocal() as db:
        for r in rows:
            stmt = insert(InstituteCatalog).values(**r)
            db.execute(stmt.on_conflict_do_update(index_elements=["name"], set_={k: r[k] for k in r if k != "name"}))
        db.commit()
    print(f"{len(rows)} institutes loaded.")


if __name__ == "__main__":
    main(sys.argv[1])
