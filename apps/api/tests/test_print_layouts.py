"""Print layout geometry (PROJECT_RULES.md §6: tests required for A4 positions and mirrored backs)."""

import io
import re
import zipfile

import pytest
from PIL import Image

from app.services import print_layouts as pl


def card(colour) -> bytes:
    b = io.BytesIO()
    Image.new("RGB", pl.CARD_PX, colour).save(b, "PNG")
    return b.getvalue()


COLOURS = [
    (200, 0, 0),
    (0, 200, 0),
    (0, 0, 200),
    (200, 200, 0),
    (0, 200, 200),
    (200, 0, 200),
    (90, 90, 90),
    (250, 120, 0),
    (120, 0, 250),
]


def test_grid_centred_on_a4_with_spec_margins():
    pos = pl.slot_positions_mm(0)
    assert pos[0] == pytest.approx((24.0, 20.1))  # §7.1: 24 mm sides, ~20 mm top/bottom
    right = pos[2][0] + pl.CARD_MM[0]
    bottom = pos[8][1] + pl.CARD_MM[1]
    assert right == pytest.approx(186.0) and bottom == pytest.approx(276.9)
    assert pl.A4_PX == (2480, 3508) and pl.CARD_PX == (638, 1011)


def test_gutter_spacing():
    pos = pl.slot_positions_mm(3)
    assert pos[1][0] - pos[0][0] == pytest.approx(54 + 3)
    assert pos[3][1] - pos[0][1] == pytest.approx(85.6 + 3)
    assert pos[0][0] == pytest.approx((210 - (3 * 54 + 6)) / 2)


@pytest.mark.parametrize("gutter", [0, 3])
def test_backs_mirror_exactly_for_long_edge_duplex(gutter):
    """After a long-edge flip a point at x on the front sits at 210 - x on the back."""
    pos = pl.slot_positions_mm(gutter)
    for i in range(9):
        fx, fy = pos[i]
        bx, by = pos[pl.back_slot(i)]
        assert bx == pytest.approx(210 - fx - 54)
        assert by == pytest.approx(fy)
    assert [pl.back_slot(i) for i in range(9)] == [2, 1, 0, 5, 4, 3, 8, 7, 6]


def _centre(page: Image.Image, slot: int) -> tuple:
    x, y = pl.slot_positions_mm(0)[slot]
    return page.getpixel((pl.px(x + 27), pl.px(y + 42.8)))


def test_front_and_back_sheets_place_cards_where_expected():
    cards = [card(c) for c in COLOURS]
    front = pl.sheet(cards, "front")
    back = pl.sheet(cards, "back")
    for i, c in enumerate(COLOURS):
        assert _centre(front, i) == c
        assert _centre(back, pl.back_slot(i)) == c


def test_partial_last_sheet_leaves_slots_blank():
    page = pl.sheet([card(COLOURS[0])], "back")
    assert _centre(page, 2) == COLOURS[0]  # card 1's back goes to the top-right slot
    assert _centre(page, 0) == (255, 255, 255)


def test_crop_marks_stay_off_the_cards():
    page = pl.sheet([card((255, 255, 255))] * 9, "front")
    x0, y0 = pl.slot_positions_mm(0)[0]
    # marks exist in the top margin above the first card edge ...
    assert page.getpixel((pl.px(x0), pl.px(y0 - 3))) == (0, 0, 0)
    # ... but never inside a card
    assert page.getpixel((pl.px(x0 + 1), pl.px(y0 + 1))) == (255, 255, 255)


def _pages(pdf: bytes) -> int:
    return len(re.findall(rb"/Type\s*/Page[^s]", pdf))


def test_duplex_pages_alternate_and_partial_sheet():
    cards = [card(COLOURS[i % 9]) for i in range(10)]  # 10 cards -> 2 sheets
    assert _pages(pl.a4_9up(cards, cards, "duplex")) == 4
    assert _pages(pl.a4_9up(cards, cards, "fronts")) == 2
    assert _pages(pl.a4_9up(cards, cards, "backs")) == 2


def test_alignment_and_cr80_page_sizes():
    a = pl.alignment_test()
    assert _pages(a) == 2 and b"/MediaBox [ 0 0 595.2 841.92 ]" in a  # A4 in points
    c = pl.cr80_single([card(COLOURS[0])], [card(COLOURS[1])])
    assert _pages(c) == 2
    m = re.search(rb"/MediaBox \[ 0 0 ([\d.]+) ([\d.]+) \]", c)
    w_mm, h_mm = (float(v) / 72 * 25.4 for v in m.groups())
    assert w_mm == pytest.approx(54, abs=0.1) and h_mm == pytest.approx(85.6, abs=0.1)


def test_png_zip_names():
    z = zipfile.ZipFile(io.BytesIO(pl.png_zip([("GTC27-QAU-00041-X", b"f", b"b")])))
    assert z.namelist() == ["0001_GTC27-QAU-00041-X_front.png", "0001_GTC27-QAU-00041-X_back.png"]
