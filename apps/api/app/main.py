from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.config import get_settings
from app.routers import health, public
from app.services.keyring import get_keyring


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Fail fast on a missing or unsafe signing key outside local development.
    ring = get_keyring()
    if get_settings().app_env in ("staging", "production") and ring.signer is None:
        raise RuntimeError("QR_SIGNING_KEY_PATH is required outside local development")
    yield


app = FastAPI(title="GTC Registrations API", version="0.1.0", lifespan=lifespan)
app.include_router(health.router)
app.include_router(public.router)
