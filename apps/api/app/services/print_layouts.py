"""Print files for institutes' own printers (CARD_DESIGN.md §7). Pure functions on 300 DPI card PNGs.

A4 9-up: 3 x 3 CR80 cards (54 x 85.6 mm) centred on A4; backs are mirrored left<->right so that after duplex
long-edge printing each back lands behind its front. All geometry is in mm and converted at 300 DPI.
"""

from __future__ import annotations

import io
import zipfile
from collections.abc import Sequence

from PIL import Image, ImageDraw, ImageFont

DPI = 300
A4_MM = (210.0, 297.0)
CARD_MM = (54.0, 85.6)
COLS = ROWS = 3
PER_SHEET = COLS * ROWS
MARK_LEN_MM, MARK_GAP_MM = 5.0, 1.0


def px(mm: float) -> int:
    return round(mm * DPI / 25.4)


A4_PX = (px(A4_MM[0]), px(A4_MM[1]))  # 2480 x 3508
CARD_PX = (px(CARD_MM[0]), px(CARD_MM[1]))  # 638 x 1011


def slot_positions_mm(gutter_mm: float = 0.0) -> list[tuple[float, float]]:
    """Top-left corner of each of the 9 slots, row-major, grid centred on A4 (§7.1)."""
    w = COLS * CARD_MM[0] + (COLS - 1) * gutter_mm
    h = ROWS * CARD_MM[1] + (ROWS - 1) * gutter_mm
    x0, y0 = (A4_MM[0] - w) / 2, (A4_MM[1] - h) / 2
    return [
        (x0 + c * (CARD_MM[0] + gutter_mm), y0 + r * (CARD_MM[1] + gutter_mm)) for r in range(ROWS) for c in range(COLS)
    ]


def back_slot(front_slot: int) -> int:
    """Duplex long-edge flips the sheet left<->right: column c on the front is column 2-c on the back."""
    r, c = divmod(front_slot, COLS)
    return r * COLS + (COLS - 1 - c)


def _blank_page() -> Image.Image:
    return Image.new("RGB", A4_PX, "white")


def _crop_marks(page: Image.Image, gutter_mm: float) -> None:
    """Short marks in the margin on every card edge, so cutting lines are visible without printing on the cards."""
    d = ImageDraw.Draw(page)
    pos = slot_positions_mm(gutter_mm)
    xs = sorted({x for x, _ in pos} | {x + CARD_MM[0] for x, _ in pos})
    ys = sorted({y for _, y in pos} | {y + CARD_MM[1] for _, y in pos})
    top, bottom, left, right = ys[0], ys[-1], xs[0], xs[-1]
    for x in xs:
        d.line([(px(x), px(top - MARK_GAP_MM - MARK_LEN_MM)), (px(x), px(top - MARK_GAP_MM))], fill="black", width=2)
        d.line(
            [(px(x), px(bottom + MARK_GAP_MM)), (px(x), px(bottom + MARK_GAP_MM + MARK_LEN_MM))], fill="black", width=2
        )
    for y in ys:
        d.line([(px(left - MARK_GAP_MM - MARK_LEN_MM), px(y)), (px(left - MARK_GAP_MM), px(y))], fill="black", width=2)
        d.line(
            [(px(right + MARK_GAP_MM), px(y)), (px(right + MARK_GAP_MM + MARK_LEN_MM), px(y))], fill="black", width=2
        )


def _card_img(png: bytes) -> Image.Image:
    im = Image.open(io.BytesIO(png)).convert("RGB")
    return im if im.size == CARD_PX else im.resize(CARD_PX, Image.LANCZOS)


def sheet(cards: Sequence[bytes], side: str, gutter_mm: float = 0.0) -> Image.Image:
    """One A4 page with up to 9 card sides. side='back' places card i at the mirrored slot."""
    assert side in ("front", "back") and len(cards) <= PER_SHEET
    page = _blank_page()
    pos = slot_positions_mm(gutter_mm)
    for i, png in enumerate(cards):
        slot = back_slot(i) if side == "back" else i
        x, y = pos[slot]
        page.paste(_card_img(png), (px(x), px(y)))
    _crop_marks(page, gutter_mm)
    return page


def _pdf(pages: list[Image.Image]) -> bytes:
    buf = io.BytesIO()
    pages[0].save(buf, "PDF", save_all=True, append_images=pages[1:], resolution=DPI, quality=95)
    return buf.getvalue()


def _chunks(seq: Sequence, n: int):
    for i in range(0, len(seq), n):
        yield seq[i : i + n]


def a4_9up(fronts: Sequence[bytes], backs: Sequence[bytes], mode: str, gutter_mm: float = 0.0) -> bytes:
    """mode: duplex (front page, back page, ...), fronts, backs. Last sheet may be partial (§7.1)."""
    pages = []
    for f, b in zip(_chunks(fronts, PER_SHEET), _chunks(backs, PER_SHEET), strict=True):
        if mode in ("duplex", "fronts"):
            pages.append(sheet(f, "front", gutter_mm))
        if mode in ("duplex", "backs"):
            pages.append(sheet(b, "back", gutter_mm))
    return _pdf(pages)


def _font(size_px: int):
    for p in ("/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(p, size_px)
        except OSError:
            continue
    return ImageFont.load_default()


def alignment_test(gutter_mm: float = 0.0) -> bytes:
    """Two pages for a duplex test print: card outlines with numbered slots and corner crosshairs. Hold the
    printed sheet to the light: each back number must sit exactly behind the same front number (§7.1)."""
    pages = []
    pos = slot_positions_mm(gutter_mm)
    for side in ("front", "back"):
        page = _blank_page()
        d = ImageDraw.Draw(page)
        big, small = _font(px(14)), _font(px(4))
        for i in range(PER_SHEET):
            x, y = pos[back_slot(i) if side == "back" else i]
            x1, y1 = x + CARD_MM[0], y + CARD_MM[1]
            d.rectangle([px(x), px(y), px(x1), px(y1)], outline=(150, 150, 150), width=2)
            for cx, cy in ((x, y), (x1, y), (x, y1), (x1, y1)):
                d.line([(px(cx - 3), px(cy)), (px(cx + 3), px(cy))], fill="black", width=2)
                d.line([(px(cx), px(cy - 3)), (px(cx), px(cy + 3))], fill="black", width=2)
            d.text((px(x + CARD_MM[0] / 2), px(y + CARD_MM[1] / 2)), str(i + 1), fill="black", font=big, anchor="mm")
            d.text(
                (px(x + CARD_MM[0] / 2), px(y + CARD_MM[1] / 2 + 12)),
                side.upper(),
                fill="black",
                font=small,
                anchor="mm",
            )
        title = (
            "ALIGNMENT TEST - FRONT. Print this file double-sided (flip on long edge)."
            if side == "front"
            else "ALIGNMENT TEST - BACK. Each number should be behind the same number on the front."
        )
        d.text((px(A4_MM[0] / 2), px(8)), title, fill="black", font=small, anchor="mm")
        _crop_marks(page, gutter_mm)
        pages.append(page)
    return _pdf(pages)


def cr80_single(fronts: Sequence[bytes], backs: Sequence[bytes]) -> bytes:
    """One card per two pages (front, back), page size 54 x 85.6 mm, for PVC card printers (§7.2)."""
    pages = []
    for f, b in zip(fronts, backs, strict=True):
        pages += [_card_img(f), _card_img(b)]
    return _pdf(pages)


def to_jpeg(png: bytes) -> bytes:
    """A card side as JPEG at 300 DPI (same pixels as the PNG; quality 95 keeps the QR crisp)."""
    buf = io.BytesIO()
    _card_img(png).save(buf, "JPEG", quality=95, dpi=(DPI, DPI), subsampling=0)
    return buf.getvalue()


def jpeg_zip(items: Sequence[tuple[str, bytes, bytes]]) -> bytes:
    """items: (attendee_code, front_png, back_png) -> 0001_<code>_front.jpg ... (JPEG option, §7.3)."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:  # JPEGs are already compressed
        for n, (code, f, b) in enumerate(items, 1):
            z.writestr(f"{n:04d}_{code}_front.jpg", to_jpeg(f))
            z.writestr(f"{n:04d}_{code}_back.jpg", to_jpeg(b))
    return buf.getvalue()


def png_zip(items: Sequence[tuple[str, bytes, bytes]]) -> bytes:
    """items: (attendee_code, front, back) -> 0001_<code>_front.png ... (§7.3)."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for n, (code, f, b) in enumerate(items, 1):
            z.writestr(f"{n:04d}_{code}_front.png", f)
            z.writestr(f"{n:04d}_{code}_back.png", b)
    return buf.getvalue()
