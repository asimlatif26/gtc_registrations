import pytest

from app.errors import AppError
from app.models import IdType
from app.services import cnic


def test_cnic_normalised_and_round_trips():
    p = cnic.protect(IdType.cnic, "35202-1234567-1")
    assert p["id_last4"] == "5671"
    assert cnic.decrypt(p["id_number_enc"]) == "3520212345671"
    assert cnic.protect(IdType.cnic, "3520212345671")["id_number_hmac"] == p["id_number_hmac"]


def test_encryption_is_randomised():
    a, b = cnic.encrypt("3520212345671"), cnic.encrypt("3520212345671")
    assert a != b and b"3520212345671" not in a


def test_bform_shares_namespace_with_cnic():
    assert cnic.id_hmac(IdType.cnic, "1" * 13) == cnic.id_hmac(IdType.bform, "1" * 13)
    assert cnic.id_hmac(IdType.passport, "AB1234567") != cnic.id_hmac(IdType.cnic, "1" * 13)


@pytest.mark.parametrize("bad", ["12345", "35202-1234567", "abcde-fghijkl-m", ""])
def test_invalid_cnic_rejected(bad):
    with pytest.raises(AppError):
        cnic.normalise(IdType.cnic, bad)


def test_passport_and_mask():
    assert cnic.normalise(IdType.passport, " ab 1234567 ") == "AB1234567"
    assert cnic.mask_cnic("5671") == "•••••-•••••••567-1"
