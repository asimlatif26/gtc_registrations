import os
import stat

import pytest

from app.services.signing_keys import KeyError_, build_keyring, generate_key_files, load_signer


def test_generate_creates_private_file_with_0600(tmp_path):
    priv, pub, vk = generate_key_files("gtcstg1", tmp_path)
    assert stat.S_IMODE(priv.stat().st_mode) == 0o600
    assert pub.read_text().strip()
    signer = load_signer("gtcstg1", priv, strict_permissions=True)
    assert bytes(signer.verify_key) == bytes(vk)


def test_generate_refuses_to_overwrite(tmp_path):
    generate_key_files("gtc27a", tmp_path)
    with pytest.raises(KeyError_, match="refusing to overwrite"):
        generate_key_files("gtc27a", tmp_path)


@pytest.mark.parametrize("kid", ["", "ab", "GTC27A", "gtc-27a", "a" * 17, "../x"])
def test_bad_kid_rejected(tmp_path, kid):
    with pytest.raises(KeyError_):
        generate_key_files(kid, tmp_path)


def test_world_readable_key_rejected_when_strict(tmp_path):
    priv, _, _ = generate_key_files("gtc27a", tmp_path)
    os.chmod(priv, 0o644)
    with pytest.raises(KeyError_, match="chmod 600"):
        load_signer("gtc27a", priv, strict_permissions=True)
    load_signer("gtc27a", priv, strict_permissions=False)  # tolerated locally


def test_errors_and_repr_never_contain_key_material(tmp_path):
    priv, _, _ = generate_key_files("gtc27a", tmp_path)
    seed_text = priv.read_text().strip()
    signer = load_signer("gtc27a", priv, strict_permissions=True)
    assert seed_text not in repr(signer)
    priv.write_text(seed_text[:-4] + "\n")
    with pytest.raises(KeyError_) as exc:
        load_signer("gtc27a", priv, strict_permissions=False)
    assert seed_text[:10] not in str(exc.value)


def test_mismatched_public_key_file_is_detected(tmp_path):
    a = tmp_path / "a"
    b = tmp_path / "b"
    generate_key_files("gtc27a", a)
    generate_key_files("gtc27a", b)
    (a / "gtc27a.pub").write_text((b / "gtc27a.pub").read_text())
    with pytest.raises(KeyError_, match="two different public keys"):
        build_keyring(kid="gtc27a", key_path=a / "gtc27a.ed25519", public_dir=a, strict_permissions=False)


def test_keyring_without_private_key_only_verifies(tmp_path):
    generate_key_files("gtc27a", tmp_path)
    (tmp_path / "gtc27a.ed25519").unlink()
    ring = build_keyring(kid="gtc27a", key_path=None, public_dir=tmp_path, strict_permissions=True)
    assert ring.signer is None
    assert [k["kid"] for k in ring.public_keys()] == ["gtc27a"]
