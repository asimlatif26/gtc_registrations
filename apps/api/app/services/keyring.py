"""Process-wide key ring built from settings."""

from functools import lru_cache

from app.config import get_settings
from app.services.signing_keys import KeyRing, build_keyring


@lru_cache
def get_keyring() -> KeyRing:
    s = get_settings()
    return build_keyring(
        kid=s.qr_signing_kid,
        key_path=s.qr_signing_key_path,
        public_dir=s.qr_public_keys_dir,
        strict_permissions=s.app_env in ("staging", "production"),
    )
