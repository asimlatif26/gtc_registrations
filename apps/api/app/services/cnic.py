"""ID numbers (CNIC, B-Form, passport): validate, encrypt (AES-256-GCM), keyed HMAC for duplicates, mask.
Rule 1/2: never stored, logged or returned in plaintext; show last 4 only."""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import re

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.config import get_settings
from app.errors import AppError
from app.models.person import IdType

CNIC_RE = re.compile(r"^\d{13}$")  # CNIC and B-Form share the 13-digit NADRA format
PASSPORT_RE = re.compile(r"^[A-Z0-9]{6,12}$")


def normalise(id_type: IdType, raw: str) -> str:
    if id_type in (IdType.cnic, IdType.bform):
        digits = re.sub(r"[\s-]", "", raw or "")
        if not CNIC_RE.match(digits):
            raise AppError(
                "VALIDATION", "Enter the 13-digit number, e.g. 12345-1234567-1.", 422, {"id_number": "invalid"}
            )
        return digits
    val = re.sub(r"\s", "", raw or "").upper()
    if not PASSPORT_RE.match(val):
        raise AppError("VALIDATION", "Enter a valid passport number.", 422, {"id_number": "invalid"})
    return val


def _keys() -> tuple[bytes, bytes]:
    s = get_settings()
    return base64.b64decode(s.id_enc_key_b64), base64.b64decode(s.id_hmac_key_b64)


def encrypt(value: str) -> bytes:
    enc_key, _ = _keys()
    nonce = os.urandom(12)
    return nonce + AESGCM(enc_key).encrypt(nonce, value.encode(), b"gtc-id-v1")


def decrypt(blob: bytes) -> str:
    enc_key, _ = _keys()
    return AESGCM(enc_key).decrypt(blob[:12], blob[12:], b"gtc-id-v1").decode()


def id_hmac(id_type: IdType, value: str) -> str:
    _, mac_key = _keys()
    # CNIC and B-Form numbers come from the same NADRA space, so they share a namespace.
    ns = "nadra" if id_type in (IdType.cnic, IdType.bform) else "passport"
    return hmac.new(mac_key, f"{ns}:{value}".encode(), hashlib.sha256).hexdigest()


def mask_cnic(last4: str) -> str:
    return f"•••••-•••••••{last4[:-1]}-{last4[-1]}" if len(last4) == 4 else "••••"


def protect(id_type: IdType, raw: str) -> dict:
    v = normalise(id_type, raw)
    return {"id_number_enc": encrypt(v), "id_number_hmac": id_hmac(id_type, v), "id_last4": v[-4:]}
