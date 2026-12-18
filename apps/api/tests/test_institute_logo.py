import io

import pytest
from PIL import Image

from app.errors import AppError
from app.services.institute_logo import OUTPUT_PX, process_logo
from tests.logo_factory import SVG_LOGO, make_png


def _open(png):
    return Image.open(io.BytesIO(png))


def test_transparent_png_is_trimmed_and_normalised():
    out = process_logo(make_png(size=800, shapes=(((30, 120, 60), 0.5),)))
    img = _open(out.png)
    assert img.mode == "RGBA" and max(img.size) == OUTPUT_PX
    assert out.had_transparency and not out.warnings
    # trimmed: the circle now touches the edges
    assert img.getchannel("A").getbbox() == (0, 0, img.width, img.height)


def test_small_png_rejected():
    with pytest.raises(AppError) as e:
        process_logo(make_png(size=300))
    assert e.value.code == "LOGO_REJECTED"


def test_non_png_rejected():
    buf = io.BytesIO()
    Image.new("RGB", (800, 800), "red").save(buf, "JPEG")
    with pytest.raises(AppError):
        process_logo(buf.getvalue())


def test_opaque_white_background_is_knocked_out():
    out = process_logo(make_png(size=900, bg=(255, 255, 255, 255), shapes=(((200, 30, 30), 0.5),), mode="RGB"))
    img = _open(out.png)
    assert out.warnings  # tells the applicant to check the preview
    assert img.getpixel((0, 0))[3] == 0  # corner outside the circle is transparent
    assert img.getpixel((img.width // 2, img.height // 2))[3] == 255


def test_svg_sanitised_and_rasterised():
    out = process_logo(SVG_LOGO)
    assert out.svg is not None
    assert b"script" not in out.svg and b"onclick" not in out.svg and b"example.invalid" not in out.svg
    img = _open(out.png)
    assert max(img.size) == OUTPUT_PX


def test_output_has_no_metadata():
    src = Image.open(io.BytesIO(make_png()))
    buf = io.BytesIO()
    from PIL import PngImagePlugin

    info = PngImagePlugin.PngInfo()
    info.add_text("Author", "someone@example.com")
    src.save(buf, "PNG", pnginfo=info)
    out = process_logo(buf.getvalue())
    assert "Author" not in _open(out.png).info


def test_svg_external_css_removed():
    from app.services.institute_logo import _sanitise_svg

    svg = (
        b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><style>@import url(http://x.invalid/a.css);'
        b'</style><rect width="10" height="10" fill="url(#g)" style="fill:url(http://x.invalid/p)"/></svg>'
    )
    out = _sanitise_svg(svg)
    assert b"x.invalid" not in out and b"url(#g)" in out
