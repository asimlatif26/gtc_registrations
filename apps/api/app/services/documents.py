"""Student ID card images (rule 1): re-encoded server-side, then AES-256-GCM encrypted before storage.
Only ciphertext reaches the bucket; the key comes from DOC_ENC_KEY_B64. PDFs are not accepted yet (OPEN_QUESTIONS)."""

import base64
import hashlib
import io
import os
from dataclasses import dataclass

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from PIL import Image, ImageOps

from app.config import get_settings
from app.errors import AppError

MAX_BYTES = 5 * 1024 * 1024  # REQUIREMENTS.md §3
MAX_SIDE = 2000
_AAD = b"gtc-doc-v1"


@dataclass(frozen=True)
class EncryptedDoc:
    blob: bytes  # nonce + ciphertext
    sha256: str  # of the re-encoded plaintext
    size_bytes: int
    mime: str = "image/jpeg"


def _key() -> bytes:
    return base64.b64decode(get_settings().doc_enc_key_b64)


def reencode_student_card(data: bytes) -> bytes:
    if len(data) > MAX_BYTES:
        raise AppError("VALIDATION", "The ID card image is larger than 5 MB.", 422, {"file": "too_large"})
    try:
        img = Image.open(io.BytesIO(data))
        if img.format not in {"JPEG", "PNG", "WEBP"}:
            raise ValueError
        img = ImageOps.exif_transpose(img).convert("RGB")
    except Exception as e:
        raise AppError(
            "VALIDATION", "Please upload a photo of your student ID card (JPEG or PNG).", 422, {"file": "type"}
        ) from e
    if max(img.size) < 400:
        raise AppError("VALIDATION", "The ID card image is too small to read.", 422, {"file": "too_small"})
    img.thumbnail((MAX_SIDE, MAX_SIDE), Image.LANCZOS)
    b = io.BytesIO()
    img.save(b, "JPEG", quality=85)
    return b.getvalue()


def encrypt(plain: bytes) -> EncryptedDoc:
    nonce = os.urandom(12)
    blob = nonce + AESGCM(_key()).encrypt(nonce, plain, _AAD)
    return EncryptedDoc(blob=blob, sha256=hashlib.sha256(plain).hexdigest(), size_bytes=len(plain))


def decrypt(blob: bytes) -> bytes:
    return AESGCM(_key()).decrypt(blob[:12], blob[12:], _AAD)
