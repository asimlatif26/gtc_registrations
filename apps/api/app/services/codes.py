"""Join codes (`QAU-7K3P`) and helpers. Unambiguous alphabet: no 0/O, 1/I/L."""

import re
import secrets

ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"
JOIN_SUFFIX_LEN = 4
SHORT_CODE_RE = re.compile(r"^[A-Z0-9]{2,6}$")


def new_join_code(short_code: str) -> str:
    suffix = "".join(secrets.choice(ALPHABET) for _ in range(JOIN_SUFFIX_LEN))
    return f"{short_code}-{suffix}"


def normalise_join_code(code: str) -> str:
    return code.strip().upper().replace(" ", "")


def is_valid_short_code(code: str) -> bool:
    return bool(SHORT_CODE_RE.match(code))
