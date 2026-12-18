"""QR tokens: `GTC1` cards and `GTS1` paper slips (docs/QR_SPEC.md).

Token = TAG "." b64url(CBOR payload) "." b64url(Ed25519 signature over the ASCII bytes TAG "." b64url(payload)).
Payloads hold no personal data. This module covers signing and the stateless verification steps 1-4 (format, issuer,
signature, expiry); revocation, superseded versions, suspended institutes and day checks need roster/database state and
are layered on top by the callers (verify router, gate app).
"""

from __future__ import annotations

import secrets
import string
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

import cbor2
from nacl.exceptions import BadSignatureError

from app.services.signing_keys import KeyRing, Signer, b64url, b64url_decode

CARD_TAG = "GTC1"
SLIP_TAG = "GTS1"
TOKEN_ID_ALPHABET = string.ascii_letters + string.digits
TOKEN_ID_LEN = 12
MAX_TOKEN_LEN = 400  # spec expects ~200-230; anything far larger is not ours


class Verdict(StrEnum):
    OK = "ok"
    NOT_OURS = "not_ours"  # RED "Not a conference card"
    UNKNOWN_ISSUER = "unknown_issuer"  # RED "Unknown issuer"
    FORGED = "forged"  # RED "Forged / tampered"
    EXPIRED = "expired"  # RED "Expired"


@dataclass(frozen=True)
class VerifyResult:
    verdict: Verdict
    tag: str | None = None
    payload: dict[str, Any] | None = None

    @property
    def ok(self) -> bool:
        return self.verdict is Verdict.OK


def new_token_id() -> str:
    return "".join(secrets.choice(TOKEN_ID_ALPHABET) for _ in range(TOKEN_ID_LEN))


def _ts(value: datetime) -> int:
    if value.tzinfo is None:
        raise ValueError("datetimes must be timezone-aware (store UTC)")
    return int(value.timestamp())


def _sign(signer: Signer, tag: str, payload: dict[str, Any]) -> str:
    body = b64url(cbor2.dumps(payload, canonical=True))
    head = f"{tag}.{body}"
    return f"{head}.{b64url(signer.sign(head.encode('ascii')))}"


def sign_card(
    signer: Signer,
    *,
    token_id: str,
    attendee_code: str,
    version: int,
    category: str,
    institute: str,
    days: int,
    issued_at: datetime,
    expires_at: datetime,
) -> str:
    """Sign a card token. `days` is the valid-days bitmask (bit 0 = first event day)."""
    payload = {
        "k": signer.kid,
        "t": token_id,
        "c": attendee_code,
        "v": version,
        "g": category,
        "s": institute,
        "d": days,
        "i": _ts(issued_at),
        "x": _ts(expires_at),
    }
    return _sign(signer, CARD_TAG, payload)


def sign_slip(signer: Signer, *, token_id: str, serial: str, expires_at: datetime) -> str:
    """Sign a paper entry slip token. No person in the QR: the binding lives on the server."""
    return _sign(signer, SLIP_TAG, {"k": signer.kid, "t": token_id, "n": serial, "x": _ts(expires_at)})


def verify(token: str, keyring: KeyRing, *, now: datetime | None = None) -> VerifyResult:
    """Steps 1-4 of QR_SPEC §4 for either tag. Never raises on bad input."""
    now = now or datetime.now(UTC)
    if not isinstance(token, str) or len(token) > MAX_TOKEN_LEN:
        return VerifyResult(Verdict.NOT_OURS)
    parts = token.strip().split(".")
    if len(parts) != 3 or parts[0] not in (CARD_TAG, SLIP_TAG):
        return VerifyResult(Verdict.NOT_OURS)
    tag, body, sig = parts
    try:
        payload = cbor2.loads(b64url_decode(body))
        signature = b64url_decode(sig)
    except Exception:  # noqa: BLE001 - any decode failure means tampered
        return VerifyResult(Verdict.FORGED, tag)
    if not isinstance(payload, dict):
        return VerifyResult(Verdict.FORGED, tag)
    verify_key = keyring.trusted.get(payload.get("k"))  # type: ignore[arg-type]
    if verify_key is None:
        return VerifyResult(Verdict.UNKNOWN_ISSUER, tag)
    try:
        verify_key.verify(f"{tag}.{body}".encode("ascii"), signature)
    except (BadSignatureError, ValueError, TypeError):
        return VerifyResult(Verdict.FORGED, tag)
    expires = payload.get("x")
    if not isinstance(expires, int) or now.timestamp() >= expires:
        return VerifyResult(Verdict.EXPIRED, tag, payload)
    return VerifyResult(Verdict.OK, tag, payload)
