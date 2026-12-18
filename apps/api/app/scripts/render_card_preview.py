"""Render card front + back design previews (300 DPI PNG) with headless Chrome, for sign-off (CARD_DESIGN.md §3-4).

Fake attendee data only (rule 11); the photo is a drawn silhouette. Event logos are read from --logos-dir
(cda.png, hec.png, qau.png: official files, kept out of git). The back's QR is a real GTC1 token signed with the
local key from .env (QR_SIGNING_KEY_PATH) and checked with services.qr.verify. Two variants:
  --institute qau   institute is QAU, so the event row shows CDA + HEC only (K2)
  --institute fake  a fake institute with a synthetic logo; event row shows all three

  uv run python -m app.scripts.render_card_preview --logos-dir ~/gtc-logos --institute qau --out /tmp/card
  -> /tmp/card_front.png, /tmp/card_back.png (+ .html)
"""

import argparse
import base64
import html
import re
import shutil
import subprocess
import tempfile
from datetime import UTC, datetime
from pathlib import Path

import segno

from app.services import institute_colour, qr
from app.services.keyring import get_keyring

TEMPLATES = Path(__file__).resolve().parents[1] / "templates"
VERIFY_URL = "gtcconference.pk/verify"  # placeholder until the domain is chosen (PLAN.md phase 0)
CHROME_CANDIDATES = ("google-chrome", "chromium", "chromium-browser", "/opt/google/chrome/chrome")
SILHOUETTE = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 260 325">'
    '<rect width="260" height="325" fill="#e8edf0"/>'
    '<circle cx="130" cy="125" r="58" fill="#9aa7b0"/>'
    '<path d="M20 325 C25 230 75 200 130 200 C185 200 235 230 240 325 Z" fill="#9aa7b0"/></svg>'
)


def render(template: str, ctx: dict) -> str:
    """Tiny Jinja-compatible subset: {{ x }} escaped, {{ x|safe }} raw."""

    def sub(m: re.Match) -> str:
        key, safe = m.group(1), m.group(2)
        val = str(ctx[key])
        return val if safe else html.escape(val)

    return re.sub(r"\{\{\s*(\w+)(\|safe)?\s*\}\}", sub, template)


def data_uri(data: bytes, mime: str) -> str:
    return f"data:{mime};base64,{base64.b64encode(data).decode()}"


def on_colour(hex_colour: str) -> str:
    contrast = institute_colour.contrast_with_white(institute_colour.hex_to_rgb01(hex_colour))
    return "#FFFFFF" if contrast >= 4.5 else "#111111"  # CARD_DESIGN.md §5


def fake_logo() -> bytes:
    from tests.logo_factory import make_png

    return make_png(size=800, shapes=(((150, 30, 45), 0.9), ((255, 255, 255), 0.62), ((150, 30, 45), 0.4)))


def qr_svg(code: str, short: str) -> str:
    signer = get_keyring().signer
    if signer is None:
        raise SystemExit("No signing key: set QR_SIGNING_KEY_PATH in apps/api/.env (LOCAL_SETUP.md §4)")
    token = qr.sign_card(
        signer,
        token_id=qr.new_token_id(),
        attendee_code=code,
        version=1,
        category="ST",
        institute=short,
        days=0b111,
        issued_at=datetime.now(UTC),
        expires_at=datetime(2027, 1, 22, tzinfo=UTC),
    )
    result = qr.verify(token, get_keyring())
    assert result.verdict == qr.Verdict.OK, result
    sym = segno.make(token, error="q", micro=False, boost_error=False)  # level Q per QR_SPEC.md
    print(f"QR: {len(token)} chars, version {sym.version}, level {sym.error}, verdict {result.verdict}")
    return sym.svg_inline(scale=1, border=4, dark="#000", light="#fff", omitsize=True)


def build_context(institute: str, logos_dir: Path) -> dict:
    logo = {n: (logos_dir / f"{n}.png").read_bytes() for n in ("cda", "hec", "qau")}
    if institute == "qau":
        inst_logo, short, code = logo["qau"], "QAU", "GTC27-QAU-00041-K"
        event = ["cda", "hec"]  # K2: QAU shown once, in the band
        address = ["Dept. of Plant Sciences", "Quaid-i-Azam University", "Islamabad"]
        phone = "051-XXXXXXX"  # placeholder, as in CARD_DESIGN.md §4
    else:
        inst_logo, short, code = fake_logo(), "FUS", "GTC27-FUS-00041-K"
        event = ["cda", "hec", "qau"]
        address = ["Dept. of Botany", "Fakeland University of Science", "Islamabad"]
        phone = "051-1234567"
    colour = institute_colour.suggest_colours(inst_logo)["recommended"]
    boxes = "".join(f'<div class="box"><img src="{data_uri(logo[n], "image/png")}" alt=""></div>' for n in event)
    return {
        "colour": colour,
        "on_colour": on_colour(colour),
        "event_logos_html": boxes,
        "photo_src": data_uri(SILHOUETTE.encode(), "image/svg+xml"),
        "name": "Ayesha Khan",
        "name_pt": 12,
        "prog_pt": 6,
        "version_html": "",
        "days_html": "".join(f'<div class="day">{d}</div>' for d in ("19 JAN", "20 JAN", "21 JAN")),
        "programme": "BS Botany · Semester 6",
        "institute_logo_src": data_uri(inst_logo, "image/png"),
        "short_name": short,
        "category": "STUDENT",
        "code": code,
        "qr_svg": qr_svg(code, short),
        "verify_url": VERIFY_URL,
        "address_html": "<br>".join(html.escape(line) for line in address),
        "phone": phone,
    }


def screenshot(html_path: Path, out: Path) -> None:
    chrome = next((c for c in CHROME_CANDIDATES if shutil.which(c)), None)
    if not chrome:
        raise SystemExit("Chrome/Chromium not found")
    # 300 DPI: device scale 300/96; 54 x 85.6 mm = 204.1 x 323.5 CSS px.
    subprocess.run(  # noqa: S603 - fixed argv, local file only
        [chrome, "--headless", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=3.125",
         "--window-size=204,324", f"--screenshot={out}", html_path.as_uri()],
        check=True, capture_output=True, timeout=60,
    )  # fmt: skip


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--logos-dir", type=Path, required=True)
    ap.add_argument("--institute", choices=("qau", "fake"), default="qau")
    ap.add_argument("--out", type=Path, required=True, help="path prefix; _front.png and _back.png are added")
    a = ap.parse_args()
    ctx = build_context(a.institute, a.logos_dir)
    with tempfile.TemporaryDirectory() as d:
        for side in ("front", "back"):
            page = render((TEMPLATES / f"card_{side}.html").read_text(), ctx)
            p = Path(d) / f"{side}.html"
            p.write_text(page)
            out = a.out.with_name(f"{a.out.name}_{side}.png").resolve()
            screenshot(p, out)
            out.with_suffix(".html").write_text(page)
            print(f"wrote {out}")


if __name__ == "__main__":
    main()
