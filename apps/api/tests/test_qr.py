import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from nacl.signing import VerifyKey

from app.scripts import export_qr_vectors
from app.services import qr
from app.services.signing_keys import KeyRing, b64url_decode, generate_key_files, load_signer

VECTORS = Path(__file__).parent / "vectors" / "qr_vectors.json"
EXPIRES = datetime(2027, 1, 21, 19, 0, tzinfo=UTC)
NOW = datetime(2027, 1, 19, 4, 0, tzinfo=UTC)


def make_ring(tmp_path):
    priv, _, _ = generate_key_files("gtc27a", tmp_path)
    signer = load_signer("gtc27a", priv, strict_permissions=True)
    ring = KeyRing(signer=signer)
    ring.add_trusted("gtc27a", signer.verify_key)
    return ring


def card(ring, **over):
    args = dict(
        token_id=qr.new_token_id(),
        attendee_code="GTC27-QAU-00041-K",
        version=1,
        category="ST",
        institute="QAU",
        days=7,
        issued_at=NOW - timedelta(days=10),
        expires_at=EXPIRES,
    )
    return qr.sign_card(ring.signer, **{**args, **over})


def test_card_roundtrip_and_no_personal_data(tmp_path):
    ring = make_ring(tmp_path)
    token = card(ring)
    assert token.startswith("GTC1.") and len(token) <= 230
    res = qr.verify(token, ring, now=NOW)
    assert res.ok and res.tag == "GTC1"
    assert set(res.payload) == {"k", "t", "c", "v", "g", "s", "d", "i", "x"}


def test_slip_roundtrip(tmp_path):
    ring = make_ring(tmp_path)
    token = qr.sign_slip(ring.signer, token_id=qr.new_token_id(), serial="S-0142", expires_at=EXPIRES)
    res = qr.verify(token, ring, now=NOW)
    assert res.ok and res.tag == "GTS1" and res.payload["n"] == "S-0142"


def test_tag_swap_breaks_signature(tmp_path):
    ring = make_ring(tmp_path)
    token = qr.sign_slip(ring.signer, token_id=qr.new_token_id(), serial="S-0001", expires_at=EXPIRES)
    assert qr.verify("GTC1." + token.split(".", 1)[1], ring, now=NOW).verdict is qr.Verdict.FORGED


def test_expired_at_exact_boundary(tmp_path):
    ring = make_ring(tmp_path)
    assert qr.verify(card(ring), ring, now=EXPIRES).verdict is qr.Verdict.EXPIRED


def test_naive_datetime_rejected(tmp_path):
    ring = make_ring(tmp_path)
    try:
        card(ring, expires_at=datetime(2027, 1, 22))
    except ValueError:
        return
    raise AssertionError("naive datetime accepted")


def test_garbage_never_raises(tmp_path):
    ring = make_ring(tmp_path)
    for junk in ["", "GTC1..", "GTC1.!!!.???", "GTC1.AAAA.AAAA", "x" * 5000, "GTC1." + "A" * 50 + "." + "A" * 86]:
        assert not qr.verify(junk, ring, now=NOW).ok


def test_token_ids_are_random_and_well_formed():
    ids = {qr.new_token_id() for _ in range(1000)}
    assert len(ids) == 1000
    assert all(len(i) == 12 and i.isalnum() for i in ids)


def test_committed_vectors_are_current_and_pass():
    committed = json.loads(VECTORS.read_text())
    assert committed == json.loads(json.dumps(export_qr_vectors.build())), "re-run app.scripts.export_qr_vectors"
    ring = KeyRing()
    for k in committed["keys"]:
        ring.add_trusted(k["kid"], VerifyKey(b64url_decode(k["public_key"])))
    now = datetime.fromtimestamp(committed["now"], UTC)
    for case in committed["cases"]:
        assert qr.verify(case["token"], ring, now=now).verdict.value == case["expect"], case["name"]
