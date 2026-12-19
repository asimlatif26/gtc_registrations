"""Word (.docx) printer test: 9 real-size sample cards on A4, for visual checks on office printers (PLAN.md risk:
duplex alignment). Same geometry as the A4 9-up PDF (services.print_layouts): cards are 54 x 85.6 mm, placed at
exact page positions (floating images, independent of margins), backs mirrored for duplex flip-on-long-edge.

Pages: 1 fronts, 2 backs, 3-4 alignment test (outlines + numbers). Fake people and a fake institute (rule 11);
the event logos come from storage (load_event_logos). QRs are real tokens signed with the local key.

  uv run --with python-docx python -m app.scripts.print_test_docx --out ~/GTC_print_test.docx [--gutter 0]
(python-docx is fetched into a throwaway environment by `--with`; it is not a project dependency.)

Print at 100% / "Actual size" (never "Fit to page"), double-sided, flip on LONG edge.
"""

import argparse
import io
from datetime import UTC, datetime
from pathlib import Path

from docx import Document
from docx.oxml import parse_xml
from docx.shared import Mm, Pt
from lxml import etree
from PIL import Image, ImageDraw

from app.services import card_render, institute_colour, print_layouts, qr
from app.services.keyring import get_keyring
from tests.logo_factory import make_png

L = print_layouts
EMU_PER_MM = 36000

# Deliberately varied: short, long (auto-shrinks), two-line names, one-day and partial-day attendees, light colour.
PEOPLE = [
    ("Ali Raza", "BS Botany · Semester 4", 0b111),
    ("Ayesha Siddiqa", "MPhil Plant Sciences · Semester 2", 0b111),
    ("Muhammad Abdul Rehman Khan Niazi", "PhD Environmental Sciences · Semester 6", 0b111),
    ("Fatima Noor", "BS Biotechnology · Semester 8", 0b001),
    ("Syeda Hafsa Batool Bukhari", "BS Botany · Semester 1", 0b110),
    ("Zain Ul Abideen", "MS Forestry · Semester 3", 0b111),
    ("Hira Javed", "BS Agriculture · Semester 5", 0b011),
    ("Abdullah Bin Tariq Mehmood", "BS Microbiology · Semester 7", 0b111),
    ("Sana Ullah", "PhD Plant Sciences · Semester 2", 0b100),
]
INSTITUTES = [  # fake institutes: one dark colour, one light (near-black band text, CARD_DESIGN.md §5)
    ("Fictional University of Sciences, Islamabad", "FUS", "#7A1E2C", ((122, 30, 44), 0.9)),
    ("Imaginary Institute of Botany, Lahore", "IIB", "#F2C94C", ((242, 201, 76), 0.9)),
]


def fake_photo(i: int) -> bytes:
    img = Image.new("RGB", (413, 531), (232, 237, 240))
    d = ImageDraw.Draw(img)
    tone = [(154, 167, 176), (176, 150, 130), (130, 150, 170)][i % 3]
    d.ellipse([136, 90, 276, 230], fill=tone)
    d.chord([40, 260, 373, 700], 180, 360, fill=tone)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=90)
    return buf.getvalue()


def render_cards() -> list[tuple[bytes, bytes]]:
    signer = get_keyring().signer
    if signer is None:
        raise SystemExit("No signing key: set QR_SIGNING_KEY_PATH in apps/api/.env (LOCAL_SETUP.md §4)")
    mem: dict[str, bytes] = {}
    real_maybe = card_render._maybe
    card_render._maybe = lambda key: mem.get(key) if key and key.startswith("mem:") else real_maybe(key)
    out = []
    try:
        for i, (name, prog, days) in enumerate(PEOPLE):
            inst_name, short, colour, shape = INSTITUTES[0 if i < 6 else 1]
            mem[f"mem:photo{i}"] = fake_photo(i)
            mem[f"mem:logo{short}"] = make_png(size=800, shapes=(shape, ((255, 255, 255), 0.6), (shape[0], 0.35)))
            code = f"GTC27-{short}-{i + 1:05d}-X"
            contrast = institute_colour.contrast_with_white(institute_colour.hex_to_rgb01(colour))
            snap = {
                "version": 2 if i == 8 else 1,  # one re-issued card shows the "v2" mark
                "name": name,
                "programme": prog,
                "category": "ST",
                "category_label": "STUDENT",
                "attendee_code": code,
                "days": days,
                "photo_key": f"mem:photo{i}",
                "institute_name": inst_name,
                "short_name": short,
                "short_code": short,
                "colour_hex": colour,
                "on_colour": "#FFFFFF" if contrast >= 4.5 else "#111111",
                "logo_key": f"mem:logo{short}",
                "lost_found_address": f"Department of Plant Sciences\n{inst_name}",
                "lost_found_phone": "051 0000000",
            }
            token = qr.sign_card(
                signer,
                token_id=qr.new_token_id(),
                attendee_code=code,
                version=snap["version"],
                category="ST",
                institute=short,
                days=days,
                issued_at=datetime.now(UTC),
                expires_at=datetime(2027, 1, 22, tzinfo=UTC),
            )
            r = card_render.render(snap, token)  # also checks the QR reads back
            out.append((r.front, r.back))
            print(f"  rendered {i + 1}/9  {name}")
    finally:
        card_render._maybe = real_maybe
    return out


def png_bytes(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, "PNG", dpi=(L.DPI, L.DPI))
    return buf.getvalue()


def marks_overlay(gutter_mm: float) -> bytes:
    """Transparent A4 PNG with only the crop marks (same marks as the PDF)."""
    page = Image.new("RGBA", L.A4_PX, (255, 255, 255, 0))
    L._crop_marks(page, gutter_mm)
    return png_bytes(page)


def outline_png(n: int, side: str) -> bytes:
    """Alignment-test card: grey outline, big slot number, FRONT/BACK."""
    img = Image.new("RGB", L.CARD_PX, "white")
    d = ImageDraw.Draw(img)
    w, h = L.CARD_PX
    d.rectangle([0, 0, w - 1, h - 1], outline=(150, 150, 150), width=3)
    for cx, cy in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)):
        d.line([(cx - 35, cy), (cx + 35, cy)], fill="black", width=3)
        d.line([(cx, cy - 35), (cx, cy + 35)], fill="black", width=3)
    d.text((w / 2, h / 2), str(n), fill="black", font=L._font(L.px(14)), anchor="mm")
    d.text((w / 2, h / 2 + L.px(12)), side.upper(), fill="black", font=L._font(L.px(4)), anchor="mm")
    return png_bytes(img)


_ANCHOR = """<wp:anchor xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
 distT="0" distB="0" distL="0" distR="0" simplePos="0" relativeHeight="{z}" behindDoc="{behind}" locked="1"
 layoutInCell="1" allowOverlap="1">
 <wp:simplePos x="0" y="0"/>
 <wp:positionH relativeFrom="page"><wp:posOffset>{x}</wp:posOffset></wp:positionH>
 <wp:positionV relativeFrom="page"><wp:posOffset>{y}</wp:posOffset></wp:positionV>
 <wp:extent cx="{cx}" cy="{cy}"/><wp:effectExtent l="0" t="0" r="0" b="0"/><wp:wrapNone/>
 <wp:docPr id="{id}" name="img{id}"/><wp:cNvGraphicFramePr/>{graphic}</wp:anchor>"""


def place(paragraph, png: bytes, x_mm: float, y_mm: float, w_mm: float, h_mm: float, behind: bool = False) -> None:
    """Add a picture at an exact position on the page (floating, not affected by margins or text)."""
    run = paragraph.add_run()
    run.add_picture(io.BytesIO(png), width=Mm(w_mm), height=Mm(h_mm))
    inline = run._r.xpath(".//wp:inline")[0]
    graphic = inline.xpath("./a:graphic")[0]
    place.n = getattr(place, "n", 100) + 1
    anchor = parse_xml(
        _ANCHOR.format(
            z=place.n,
            behind=int(behind),
            x=round(x_mm * EMU_PER_MM),
            y=round(y_mm * EMU_PER_MM),
            cx=round(w_mm * EMU_PER_MM),
            cy=round(h_mm * EMU_PER_MM),
            id=place.n,
            graphic=etree.tostring(graphic).decode(),
        )
    )
    inline.getparent().replace(inline, anchor)


def build(cards: list[tuple[bytes, bytes]], gutter_mm: float) -> Document:
    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Mm(L.A4_MM[0]), Mm(L.A4_MM[1])
    sec.left_margin = sec.right_margin = sec.top_margin = sec.bottom_margin = Mm(10)
    sec.header_distance = sec.footer_distance = Mm(5)
    pos = L.slot_positions_mm(gutter_mm)
    marks = marks_overlay(gutter_mm)
    pages = [
        ("front", [f for f, _ in cards], "Page 1 of 4 - card FRONTS. Print pages 1-2 double-sided, flip on long edge."),
        ("back", [b for _, b in cards], "Page 2 of 4 - card BACKS (mirrored left/right for duplex)."),
        ("front", [outline_png(i + 1, "front") for i in range(9)], "Page 3 of 4 - ALIGNMENT TEST, front."),
        ("back", [outline_png(i + 1, "back") for i in range(9)], "Page 4 of 4 - ALIGNMENT TEST, back."),
    ]
    for n, (side, imgs, title) in enumerate(pages):
        p = doc.add_paragraph()
        p.paragraph_format.page_break_before = n > 0
        p.paragraph_format.space_after = Mm(0)
        r = p.add_run(title + "  Print at 100% (Actual size), never 'Fit to page'.")
        r.font.size = Pt(8)
        place(p, marks, 0, 0, *L.A4_MM, behind=True)
        for i, png in enumerate(imgs):
            x, y = pos[L.back_slot(i) if side == "back" else i]
            place(p, png, x, y, *L.CARD_MM)
    return doc


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=Path("GTC_print_test.docx"))
    ap.add_argument("--gutter", type=float, default=0.0, help="mm between cards (0 = edge to edge, like the PDF)")
    a = ap.parse_args()
    cards = render_cards()
    build(cards, a.gutter).save(a.out)
    # Same cards as the existing PDF too, to compare Word vs PDF output on the same printer.
    pdf = a.out.with_suffix(".pdf")
    pdf.write_bytes(L.a4_9up([f for f, _ in cards], [b for _, b in cards], "duplex", a.gutter))
    pdf.with_name(pdf.stem + "_alignment.pdf").write_bytes(L.alignment_test(a.gutter))
    print(f"wrote {a.out}, {pdf} and {pdf.stem}_alignment.pdf")


if __name__ == "__main__":
    main()
