"""Render card fronts and backs to 300 DPI PNG with headless Chrome (CARD_DESIGN.md §3-4, §7.5).

Input is the card's theme_snapshot (frozen at issue time) plus the attendee photo, the institute logo and the
event logos from storage. Before a card is offered for printing its QR is decoded back from the rendered PNG and
the name/programme are checked to fit (§7.5).
"""

from __future__ import annotations

import base64
import html
import io
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import segno
from PIL import Image, ImageFont

from app.config import get_settings
from app.errors import AppError
from app.services import storage

TEMPLATES = Path(__file__).resolve().parents[1] / "templates"
EVENT_LOGOS = ("cda", "hec", "qau")  # storage keys event-logos/<name>.png (scripts/load_event_logos.py)
CARD_PX = (638, 1011)  # 54 x 85.6 mm at 300 DPI
CHROME_CANDIDATES = ("google-chrome", "chromium", "chromium-browser", "/opt/google/chrome/chrome")
FONT_CANDIDATES = (
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
)
FONT_REG_CANDIDATES = (
    "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
    "/usr/share/fonts/noto/NotoSans-Regular.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
)
NAME_WIDTH_PT = 48 / 25.4 * 72 * 0.96  # 48 mm text box, 4% safety for browser/Pillow metric differences
ONE_LINE_SIZES = (12, 11.5, 11, 10.5, 10, 9.5)
TWO_LINE_SIZES = (9, 8.5, 8)
PROG_SIZES = (6, 5.5, 5)


class CardOverflow(AppError):
    def __init__(self, what: str):
        msg = {
            "name": "The name is too long for the card. Set a shorter card name.",
            "programme": "The programme/designation is too long for the card. Shorten it.",
        }[what]
        super().__init__("CARD_OVERFLOW", msg, 422, {what: "too_long"})


# --- Text fitting --------------------------------------------------------------------------------------------------
def _font_path(candidates) -> str:
    for p in candidates:
        if Path(p).exists():
            return p
    raise RuntimeError("No card font found (install fonts-noto-core)")


@lru_cache(maxsize=32)
def _font(path: str, pt: float) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, int(pt * 10))  # measure at 10x for precision


def text_width_pt(text: str, pt: float, bold: bool = True) -> float:
    f = _font(_font_path(FONT_CANDIDATES if bold else FONT_REG_CANDIDATES), pt)
    return f.getlength(text) / 10


def _wrap(text: str, pt: float, width: float) -> list[str] | None:
    lines, cur = [], ""
    for w in text.split():
        trial = f"{cur} {w}".strip()
        if text_width_pt(trial, pt) <= width:
            cur = trial
        elif not cur or text_width_pt(w, pt) > width:
            return None  # a single word wider than the box
        else:
            lines.append(cur)
            cur = w
    lines.append(cur)
    return lines


def fit_name(name: str) -> float:
    """Largest point size at which the name fits: one line 12-9.5 pt, else two lines 9-8 pt (§3)."""
    for pt in ONE_LINE_SIZES:
        if text_width_pt(name, pt) <= NAME_WIDTH_PT:
            return pt
    for pt in TWO_LINE_SIZES:
        lines = _wrap(name, pt, NAME_WIDTH_PT)
        if lines and len(lines) <= 2:
            return pt
    raise CardOverflow("name")


def fit_programme(text: str) -> float:
    for pt in PROG_SIZES:
        if text_width_pt(text, pt, bold=False) <= NAME_WIDTH_PT:
            return pt
    raise CardOverflow("programme")


# --- Templates -----------------------------------------------------------------------------------------------------
def render_template(template: str, ctx: dict) -> str:
    """Jinja-compatible subset: {{ x }} escaped, {{ x|safe }} raw."""

    def sub(m: re.Match) -> str:
        val = str(ctx[m.group(1)])
        return val if m.group(2) else html.escape(val)

    return re.sub(r"\{\{\s*(\w+)(\|safe)?\s*\}\}", sub, template)


def data_uri(data: bytes, mime: str) -> str:
    return f"data:{mime};base64,{base64.b64encode(data).decode()}"


def _maybe(key: str | None) -> bytes | None:
    if not key:
        return None
    try:
        return storage.get(key)
    except Exception:  # noqa: BLE001 - a missing optional image must not stop rendering
        return None


def event_logo_keys(institute_short_code: str) -> list[str]:
    """K2: when the institute IS the organizer (QAU), its logo is shown once (in the band), not in the event row."""
    org = get_settings().organizer_short_code.upper()
    return [
        f"event-logos/{n}.png" for n in EVENT_LOGOS if not (n == org.lower() and institute_short_code.upper() == org)
    ]


def qr_svg(token: str) -> str:
    # Level Q, 4-module quiet zone, black on white (QR_SPEC.md §1, CARD_DESIGN.md §5).
    return segno.make(token, error="q", micro=False, boost_error=False).svg_inline(
        scale=1, border=4, dark="#000", light="#fff", omitsize=True
    )


@dataclass(frozen=True)
class RenderedCard:
    front: bytes
    back: bytes


def build_context(snap: dict, token: str) -> dict:
    name_pt = fit_name(snap["name"])
    prog_pt = fit_programme(snap["programme"]) if snap.get("programme") else 6
    logos = [b for b in (_maybe(k) for k in event_logo_keys(snap["short_code"])) if b]
    boxes = "".join(f'<div class="box"><img src="{data_uri(b, "image/png")}" alt=""></div>' for b in logos)
    inst_logo = _maybe(snap.get("logo_key"))
    photo = _maybe(snap.get("photo_key"))
    blank = data_uri(b'<svg xmlns="http://www.w3.org/2000/svg"/>', "image/svg+xml")
    version = snap.get("version", 1)
    return {
        "colour": snap["colour_hex"],
        "on_colour": snap["on_colour"],
        "event_logos_html": boxes,
        "photo_src": data_uri(photo, "image/jpeg") if photo else blank,
        "name": snap["name"],
        "name_pt": name_pt,
        "programme": snap.get("programme") or "",
        "prog_pt": prog_pt,
        "institute_logo_src": data_uri(inst_logo, "image/png") if inst_logo else blank,
        "short_name": snap["short_name"],
        "category": snap["category_label"],
        "code": snap["attendee_code"],
        "version_html": f'<span class="ver">v{version}</span>' if version > 1 else "",
        "days_html": "".join(
            f'<div class="day{"" if snap["days"] & (1 << i) else " off"}">{d}</div>'
            for i, d in enumerate(("19 JAN", "20 JAN", "21 JAN"))
        ),
        "qr_svg": qr_svg(token),
        "verify_url": get_settings().verify_url_display,
        "address_html": "<br>".join(html.escape(x) for x in snap["lost_found_address"].splitlines()),
        "phone": snap["lost_found_phone"],
    }


# --- Chrome --------------------------------------------------------------------------------------------------------
def chrome_path() -> str:
    configured = get_settings().chrome_path
    if configured:
        return str(configured)
    found = next((c for c in CHROME_CANDIDATES if shutil.which(c)), None)
    if not found:
        raise AppError("RENDER_UNAVAILABLE", "Card rendering is not available on this server (no Chrome).", 503)
    return found


def screenshot(page_html: str) -> bytes:
    with tempfile.TemporaryDirectory() as d:
        src, out = Path(d) / "card.html", Path(d) / "card.png"
        src.write_text(page_html)
        # 300 DPI: device scale 300/96; 54 x 85.6 mm = 204.1 x 323.5 CSS px.
        subprocess.run(  # noqa: S603 - fixed argv, local temp files only
            [chrome_path(), "--headless", "--disable-gpu", "--hide-scrollbars", "--no-sandbox",
             "--force-device-scale-factor=3.125", "--window-size=204,324", f"--user-data-dir={d}/profile",
             f"--screenshot={out}", src.as_uri()],
            check=True, capture_output=True, timeout=60,
        )  # fmt: skip
        img = Image.open(out).convert("RGB").crop((0, 0, *CARD_PX))
        buf = io.BytesIO()
        img.save(buf, "PNG", dpi=(300, 300))
        return buf.getvalue()


def decode_qr(png: bytes) -> str | None:
    import zxingcpp

    res = zxingcpp.read_barcodes(Image.open(io.BytesIO(png)))
    return res[0].text if res else None


def render(snap: dict, token: str) -> RenderedCard:
    ctx = build_context(snap, token)
    front = screenshot(render_template((TEMPLATES / "card_front.html").read_text(), ctx))
    back = screenshot(render_template((TEMPLATES / "card_back.html").read_text(), ctx))
    if decode_qr(back) != token:  # §7.5: never offer a card whose QR doesn't read back
        raise AppError("QR_CHECK_FAILED", f"The QR on card {snap['attendee_code']} could not be read back.", 500)
    return RenderedCard(front, back)
