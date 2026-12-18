"""Logo intake: accept PNG or SVG, re-encode server-side, trim, normalise to a transparent PNG (longest side 1000 px).

Rule 10: never store or serve the uploaded bytes as-is. SVGs are rasterised with no network or file access, and the
original SVG is kept only after it has been re-serialised (scripts and external references stripped)."""

from __future__ import annotations

import io
import re
from dataclasses import dataclass

from PIL import Image, ImageOps

from app.errors import AppError

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MIN_SOURCE_PX = 600
OUTPUT_PX = 1000
MAX_SOURCE_PIXELS = 40_000_000  # decompression-bomb guard
WHITE_BG_TOLERANCE = 12  # per-channel distance treated as "same as background" when trimming opaque logos


@dataclass
class ProcessedLogo:
    png: bytes  # transparent RGBA PNG, longest side OUTPUT_PX
    svg: bytes | None  # sanitised SVG if the upload was SVG
    width: int
    height: int
    had_transparency: bool
    warnings: list[str]


def _reject(msg: str) -> AppError:
    return AppError("LOGO_REJECTED", msg, 422)


def _sniff(data: bytes) -> str:
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    head = data[:1024].lstrip().lower()
    if head.startswith(b"<?xml") or head.startswith(b"<svg") or b"<svg" in head:
        return "svg"
    return "unknown"


def _sanitise_svg(data: bytes) -> bytes:
    """Parse with a hardened parser and drop scripts, event handlers, foreignObject and external references."""
    from lxml import etree

    parser = etree.XMLParser(
        resolve_entities=False, no_network=True, load_dtd=False, huge_tree=False, remove_comments=True, remove_pis=True
    )
    try:
        root = etree.fromstring(data, parser)
    except etree.XMLSyntaxError as e:
        raise _reject("The SVG file could not be read.") from e
    if etree.QName(root).localname != "svg":
        raise _reject("The file is not an SVG image.")
    for el in list(root.iter()):
        if not isinstance(el.tag, str):
            continue
        name = etree.QName(el).localname
        if name in {"script", "foreignObject", "iframe", "object", "embed"}:
            el.getparent().remove(el)
            continue
        for attr in list(el.attrib):
            local = etree.QName(attr).localname.lower()
            val = el.attrib[attr].strip().lower()
            if local.startswith("on"):
                del el.attrib[attr]
            elif local == "href" and not val.startswith("#") and not val.startswith("data:image/"):
                del el.attrib[attr]
            elif "url(" in val and not re.fullmatch(r"[^()]*(url\(\s*['\"]?#[^)]*\)[^()]*)+", val):
                del el.attrib[attr]  # only same-document url(#id) references are kept
        if name == "style" and el.text and ("@import" in el.text or re.search(r"url\(\s*['\"]?(?!#)", el.text)):
            el.getparent().remove(el)
    return etree.tostring(root, xml_declaration=True, encoding="utf-8")


def _rasterise_svg(svg: bytes) -> Image.Image:
    import cairosvg

    # External references were already stripped by _sanitise_svg; unsafe=False also blocks entities and file access.
    try:
        png = cairosvg.svg2png(bytestring=svg, output_width=OUTPUT_PX * 2, unsafe=False)
    except Exception as e:  # cairosvg raises many types
        raise _reject("The SVG file could not be drawn.") from e
    return Image.open(io.BytesIO(png))


def _trim(img: Image.Image) -> tuple[Image.Image, bool]:
    """Crop to content. Transparent logos trim on alpha; opaque ones trim a uniform border colour."""
    alpha = img.getchannel("A")
    had_transparency = alpha.getextrema()[0] < 250
    if had_transparency:
        bbox = alpha.point(lambda a: 255 if a > 8 else 0).getbbox()
    else:
        rgb = img.convert("RGB")
        corner = rgb.getpixel((0, 0))
        bg = Image.new("RGB", rgb.size, corner)
        from PIL import ImageChops

        diff = ImageChops.difference(rgb, bg).convert("L").point(lambda d: 255 if d > WHITE_BG_TOLERANCE else 0)
        bbox = diff.getbbox()
    if not bbox:
        raise _reject("The logo appears to be empty.")
    return img.crop(bbox), had_transparency


def _knock_out_white(img: Image.Image) -> Image.Image:
    """For an opaque logo on a near-white background, make the border-connected background transparent."""
    from PIL import ImageDraw

    rgb = img.convert("RGB")
    corner = rgb.getpixel((0, 0))
    if min(corner) < 255 - WHITE_BG_TOLERANCE * 2:
        return img  # not a white background; keep opaque
    marker = (255, 0, 255)
    work = rgb.copy()
    w, h = work.size
    for seed in [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)]:
        if work.getpixel(seed) != marker:
            ImageDraw.floodfill(work, seed, marker, thresh=WHITE_BG_TOLERANCE * 3)
    import numpy as np

    arr = np.asarray(work)
    src = np.asarray(rgb)
    # Background = pixels the flood fill changed.
    bgmask = (arr != src).any(axis=-1)
    out = np.asarray(img.convert("RGBA")).copy()
    out[bgmask, 3] = 0
    return Image.fromarray(out, "RGBA")


def process_logo(data: bytes) -> ProcessedLogo:
    if len(data) > MAX_UPLOAD_BYTES:
        raise _reject("The logo file is larger than 5 MB.")
    kind = _sniff(data)
    warnings: list[str] = []
    svg_clean: bytes | None = None
    if kind == "svg":
        svg_clean = _sanitise_svg(data)
        img = _rasterise_svg(svg_clean)
    elif kind == "png":
        Image.MAX_IMAGE_PIXELS = MAX_SOURCE_PIXELS
        try:
            img = Image.open(io.BytesIO(data))
            img.verify()
            img = Image.open(io.BytesIO(data))
            img.load()
        except Exception as e:
            raise _reject("The PNG file could not be read.") from e
        if max(img.size) < MIN_SOURCE_PX:
            raise _reject(
                f"The logo must be at least {MIN_SOURCE_PX} px on its longest side "
                f"(this one is {max(img.size)} px). An SVG works at any size."
            )
        img = ImageOps.exif_transpose(img)
    else:
        raise _reject("Please upload the logo as a PNG or SVG file.")

    img = img.convert("RGBA")
    had_transparency = img.getchannel("A").getextrema()[0] < 250
    if not had_transparency:
        knocked = _knock_out_white(img)
        if knocked is not img:
            img = knocked
            warnings.append(
                "The logo has no transparent background. The white background was removed "
                "automatically; please check the preview."
            )
    img, _ = _trim(img)

    if max(img.size) != OUTPUT_PX:
        scale = OUTPUT_PX / max(img.size)
        img = img.resize((max(1, round(img.width * scale)), max(1, round(img.height * scale))), Image.LANCZOS)
    w, h = img.size
    if max(w, h) / max(1, min(w, h)) > 4:
        warnings.append("The logo is very wide or very tall and will print small on the card.")

    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)  # fresh encode, no metadata chunks copied
    return ProcessedLogo(
        png=buf.getvalue(), svg=svg_clean, width=w, height=h, had_transparency=had_transparency, warnings=warnings
    )
