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


# --- Attendee codes: {EVENT}-{SHORT}-{NNNNN}-{C} (DATA_MODEL.md › Attendee code) ---------------------------------
B36 = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def luhn36_check(body: str) -> str:
    """Luhn mod N check character over 0-9A-Z (catches single-character typos and most adjacent swaps)."""
    n, factor, total = 36, 2, 0
    for ch in reversed(body):
        addend = factor * B36.index(ch)
        factor = 1 if factor == 2 else 2
        total += addend // n + addend % n
    return B36[(n - total % n) % n]


def luhn36_valid(body_with_check: str) -> bool:
    return luhn36_check(body_with_check[:-1]) == body_with_check[-1]


def attendee_code(event_code: str, short_code: str, seq: int) -> str:
    if not 1 <= seq <= 99999:
        raise ValueError("sequence out of range")
    body = f"{event_code}{short_code}{seq:05d}".upper()
    return f"{event_code}-{short_code}-{seq:05d}-{luhn36_check(body)}".upper()


def attendee_code_valid(code: str) -> bool:
    parts = code.upper().split("-")
    return len(parts) == 4 and len(parts[3]) == 1 and luhn36_valid("".join(parts[:3]) + parts[3])
