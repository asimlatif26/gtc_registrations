"""Public, unauthenticated endpoints."""

from fastapi import APIRouter
from pydantic import BaseModel

from app.services.keyring import get_keyring

router = APIRouter(prefix="/public", tags=["public"])


class PublicKey(BaseModel):
    kid: str
    alg: str
    public_key: str
    fingerprint: str


@router.get("/keys", response_model=list[PublicKey])
def public_keys() -> list[dict[str, str]]:
    """Trusted QR verification keys (public halves only) for the gate app, /verify and /gate."""
    return get_keyring().public_keys()
