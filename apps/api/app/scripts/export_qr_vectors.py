"""Export QR test vectors (QR_SPEC §7) for the gate app and web tests.

    uv run python -m app.scripts.export_qr_vectors > tests/vectors/qr_vectors.json

Uses a fixed, PUBLIC test seed (kid `gtctest`) so the output is deterministic. That key is for tests only and must never
be trusted by a real deployment. Covers the stateless checks (steps 1-4); revocation/version/day vectors come with the
roster in phase 3-4.
"""

import json
import sys
from datetime import UTC, datetime

from nacl.signing import SigningKey

from app.services import qr
from app.services.signing_keys import Signer, b64url

TEST_KID = "gtctest"
TEST_SEED = bytes(range(32))  # deliberately public
NOW = datetime(2027, 1, 19, 4, 0, tzinfo=UTC)  # 19 Jan 2027 09:00 PKT
ISSUED = datetime(2026, 12, 30, 7, 0, tzinfo=UTC)
EXPIRES = datetime(2027, 1, 21, 19, 0, tzinfo=UTC)  # 22 Jan 2027 00:00 PKT


def _flip(token: str, part: int) -> str:
    parts = token.split(".")
    s = parts[part]
    i = len(s) // 2
    parts[part] = s[:i] + ("A" if s[i] != "A" else "B") + s[i + 1 :]
    return ".".join(parts)


def build() -> dict:
    signer = Signer(kid=TEST_KID, _key=SigningKey(TEST_SEED))
    other = Signer(kid="gtcother", _key=SigningKey(bytes(range(1, 33))))
    card_args = dict(
        token_id="q3Zr8xP0aL2w",
        attendee_code="GTC27-QAU-00041-K",
        version=1,
        category="ST",
        institute="QAU",
        days=7,
        issued_at=ISSUED,
        expires_at=EXPIRES,
    )
    card = qr.sign_card(signer, **card_args)
    slip = qr.sign_slip(signer, token_id="Sx81kPq0ZtYw", serial="S-0142", expires_at=EXPIRES)
    expired = qr.sign_card(signer, **{**card_args, "expires_at": datetime(2027, 1, 1, tzinfo=UTC)})
    cases = [
        ("valid_card", card, "ok"),
        ("valid_slip", slip, "ok"),
        ("flipped_payload_byte", _flip(card, 1), "forged"),
        ("flipped_signature_byte", _flip(card, 2), "forged"),
        ("unknown_key", qr.sign_card(other, **card_args), "unknown_issuer"),
        ("expired", expired, "expired"),
        ("slip_tag_on_card_payload", "GTS1." + card.split(".", 1)[1], "forged"),
        ("not_ours_plain_text", "https://example.org/hello", "not_ours"),
        ("not_ours_two_parts", "GTC1.abc", "not_ours"),
    ]
    return {
        "note": "Test-only key with a public seed. Never trust kid gtctest in a deployment.",
        "now": int(NOW.timestamp()),
        "keys": [{"kid": TEST_KID, "alg": "Ed25519", "public_key": b64url(bytes(signer.verify_key))}],
        "cases": [{"name": n, "token": t, "expect": e} for n, t, e in cases],
    }


if __name__ == "__main__":
    json.dump(build(), sys.stdout, indent=2)
    sys.stdout.write("\n")
