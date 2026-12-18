"""Load the event logos (CDA, HEC, organizer QAU) into storage for card rendering. Not in git: use the official
files the organizers supply (DECISIONS C2), ideally transparent PNG or SVG; small ones can be upscaled first with
scripts/upscale_logo.py. Each goes through the same logo pipeline as institute logos.

  uv run python -m app.scripts.load_event_logos --dir /path/with/cda_hec_qau
"""

import argparse
from pathlib import Path

from app.services import card_render, institute_logo, storage


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", type=Path, required=True)
    a = ap.parse_args()
    for name in card_render.EVENT_LOGOS:
        src = next((a.dir / f"{name}.{ext}" for ext in ("svg", "png") if (a.dir / f"{name}.{ext}").exists()), None)
        if not src:
            print(f"{name}: missing ({name}.png or {name}.svg), skipped")
            continue
        p = institute_logo.process_logo(src.read_bytes())
        storage.put_at(f"event-logos/{name}.png", p.png, "image/png")
        print(f"{name}: {p.width}x{p.height} {'; '.join(p.warnings)}")


if __name__ == "__main__":
    main()
