"""Ed25519 signing key handling for QR tokens (docs/QR_SPEC.md §3, §5; PROJECT_RULES.md §5.7).

Key file format: one line, base64url (no padding) of the 32-byte Ed25519 seed. Public key file `<kid>.pub`: one line,
base64url of the 32-byte verify key. The private seed is never logged, printed, returned or put in an exception message.
"""

from __future__ import annotations

import base64
import hashlib
import os
import re
import stat
from dataclasses import dataclass, field
from pathlib import Path

from nacl.signing import SigningKey, VerifyKey

KID_RE = re.compile(r"^[a-z0-9]{3,16}$")


class KeyError_(Exception):
    """Raised for missing, malformed or unsafe key files. Messages never contain key material."""


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def b64url_decode(text: str) -> bytes:
    if not re.fullmatch(r"[A-Za-z0-9_-]*", text):
        raise ValueError("not base64url")
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def fingerprint(verify_key: VerifyKey) -> str:
    """Short, human-checkable fingerprint of a public key (first 16 hex of SHA-256)."""
    return hashlib.sha256(bytes(verify_key)).hexdigest()[:16]


def validate_kid(kid: str) -> str:
    if not KID_RE.fullmatch(kid):
        raise KeyError_("kid must be 3-16 lowercase letters or digits")
    return kid


@dataclass(frozen=True)
class Signer:
    kid: str
    _key: SigningKey = field(repr=False)

    @property
    def verify_key(self) -> VerifyKey:
        return self._key.verify_key

    def sign(self, message: bytes) -> bytes:
        return self._key.sign(message).signature

    def __repr__(self) -> str:  # never show key material
        return f"Signer(kid={self.kid!r}, fp={fingerprint(self.verify_key)})"


@dataclass
class KeyRing:
    """Trusted public keys by kid, plus (on the API server only) the active signer."""

    signer: Signer | None = None
    trusted: dict[str, VerifyKey] = field(default_factory=dict)

    def add_trusted(self, kid: str, verify_key: VerifyKey) -> None:
        existing = self.trusted.get(kid)
        if existing is not None and bytes(existing) != bytes(verify_key):
            raise KeyError_(f"two different public keys for kid {kid!r}")
        self.trusted[validate_kid(kid)] = verify_key

    def public_keys(self) -> list[dict[str, str]]:
        return [
            {"kid": kid, "alg": "Ed25519", "public_key": b64url(bytes(vk)), "fingerprint": fingerprint(vk)}
            for kid, vk in sorted(self.trusted.items())
        ]


def generate_key_files(kid: str, out_dir: Path) -> tuple[Path, Path, VerifyKey]:
    """Create `<kid>.ed25519` (0600) and `<kid>.pub`. Refuses to overwrite an existing key."""
    validate_kid(kid)
    out_dir.mkdir(parents=True, exist_ok=True)
    priv_path, pub_path = out_dir / f"{kid}.ed25519", out_dir / f"{kid}.pub"
    if priv_path.exists() or pub_path.exists():
        raise KeyError_(f"key files for {kid!r} already exist in {out_dir}; refusing to overwrite")
    key = SigningKey.generate()
    # O_EXCL + 0600 from the start, so the seed is never briefly world-readable.
    fd = os.open(priv_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as fh:
        fh.write(b64url(bytes(key)) + "\n")
    pub_path.write_text(b64url(bytes(key.verify_key)) + "\n")
    return priv_path, pub_path, key.verify_key


def load_signer(kid: str, path: Path, *, strict_permissions: bool) -> Signer:
    validate_kid(kid)
    if not path.is_file():
        raise KeyError_(f"signing key file not found for kid {kid!r}")
    mode = stat.S_IMODE(path.stat().st_mode)
    if mode & 0o077:
        if strict_permissions:
            raise KeyError_(f"signing key file for {kid!r} is readable by group/others (mode {mode:o}); chmod 600")
    try:
        seed = b64url_decode(path.read_text().strip())
    except ValueError:
        raise KeyError_(f"signing key file for {kid!r} is not base64url") from None
    if len(seed) != 32:
        raise KeyError_(f"signing key file for {kid!r} must hold a 32-byte seed")
    return Signer(kid=kid, _key=SigningKey(seed))


def load_public_key(path: Path) -> VerifyKey:
    try:
        raw = b64url_decode(path.read_text().strip())
    except ValueError:
        raise KeyError_(f"public key {path.name} is not base64url") from None
    if len(raw) != 32:
        raise KeyError_(f"public key {path.name} must be 32 bytes")
    return VerifyKey(raw)


def build_keyring(*, kid: str, key_path: Path | None, public_dir: Path | None, strict_permissions: bool) -> KeyRing:
    ring = KeyRing()
    if public_dir is not None and public_dir.is_dir():
        for pub in sorted(public_dir.glob("*.pub")):
            ring.add_trusted(pub.stem, load_public_key(pub))
    if key_path is not None:
        ring.signer = load_signer(kid, key_path, strict_permissions=strict_permissions)
        ring.add_trusted(kid, ring.signer.verify_key)  # also fails if <kid>.pub disagrees with the private key
    return ring
