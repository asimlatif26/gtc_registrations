"""Synthetic fake logos for tests (rule 11: no real institute logos)."""

import io

from PIL import Image, ImageDraw


def make_png(size=800, bg=(0, 0, 0, 0), shapes=(((30, 120, 60), 0.6),), ring=None, mode="RGBA") -> bytes:
    img = Image.new("RGBA", (size, size), bg)
    d = ImageDraw.Draw(img)
    for colour, frac in shapes:
        m = int(size * (1 - frac) / 2)
        d.ellipse([m, m, size - m, size - m], fill=colour + (255,) if len(colour) == 3 else colour)
    if ring:
        d.ellipse([size * 0.1, size * 0.1, size * 0.9, size * 0.9], outline=ring, width=int(size * 0.06))
    buf = io.BytesIO()
    (img.convert("RGB") if mode == "RGB" else img).save(buf, "PNG")
    return buf.getvalue()


SVG_LOGO = b"""<?xml version="1.0"?>
<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 100 60">
  <script>alert(1)</script>
  <rect x="0" y="0" width="100" height="60" fill="#C8102E" onclick="x()"/>
  <image xlink:href="http://example.invalid/track.png" width="10" height="10"/>
  <circle cx="50" cy="30" r="20" fill="#FFD100"/>
</svg>"""
