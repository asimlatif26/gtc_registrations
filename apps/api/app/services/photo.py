"""Attendee photos (rule 10): re-encode, strip EXIF, crop 4:5 to 600x750 + 200x250 thumbnail.
Face count / blur / brightness checks (CARD_DESIGN.md §6) are still to do (PLAN.md phase 1)."""

import io
from dataclasses import dataclass

from PIL import Image, ImageOps

from app.errors import AppError

MAX_BYTES = 8 * 1024 * 1024
Image.MAX_IMAGE_PIXELS = 40_000_000  # decompression-bomb guard


@dataclass(frozen=True)
class ProcessedPhoto:
    processed: bytes  # 600x750 JPEG
    thumb: bytes  # 200x250 JPEG


def process_photo(data: bytes) -> ProcessedPhoto:
    if len(data) > MAX_BYTES:
        raise AppError("PHOTO_REJECTED", "The photo is larger than 8 MB.", 422)
    try:
        img = Image.open(io.BytesIO(data))
        if img.format not in {"JPEG", "PNG", "WEBP"}:
            raise ValueError
        img = ImageOps.exif_transpose(img).convert("RGB")
    except Exception as e:
        raise AppError("PHOTO_REJECTED", "Please upload a JPEG or PNG photo.", 422) from e
    if min(img.size) < 300:
        raise AppError("PHOTO_REJECTED", "The photo is too small. Use one at least 600 px tall.", 422)
    processed = ImageOps.fit(img, (600, 750), Image.LANCZOS, centering=(0.5, 0.4))
    thumb = processed.resize((200, 250), Image.LANCZOS)
    out = []
    for im in (processed, thumb):
        b = io.BytesIO()
        im.save(b, "JPEG", quality=88)  # new file: no EXIF/GPS carried over
        out.append(b.getvalue())
    return ProcessedPhoto(*out)
