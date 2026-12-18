from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware

from app.config import Settings, get_settings
from app.errors import AppError, app_error_handler, validation_error_handler
from app.routers import admin_institutes, admin_ops, desk, focal, gate, health, institute_apply, public, registrant
from app.services.keyring import get_keyring


def check_secrets(s: Settings) -> None:
    """Refuse the built-in development keys outside local/test."""
    defaults = Settings.model_fields
    for name in ("id_enc_key_b64", "id_hmac_key_b64", "app_token_secret", "doc_enc_key_b64"):
        if getattr(s, name) == defaults[name].default:
            raise RuntimeError(f"{name.upper()} must be set outside local development")


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Fail fast on a missing or unsafe signing key outside local development.
    ring = get_keyring()
    if get_settings().app_env in ("staging", "production") and ring.signer is None:
        raise RuntimeError("QR_SIGNING_KEY_PATH is required outside local development")
    if get_settings().app_env in ("staging", "production"):
        check_secrets(get_settings())
    yield


app = FastAPI(title="GTC Registrations API", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[get_settings().public_base_url],
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "X-Application-Token", "X-Registrant-Token"],
)
app.include_router(health.router)
app.include_router(public.router)
app.include_router(institute_apply.router)
app.include_router(admin_institutes.router)
app.include_router(registrant.router)
app.include_router(focal.router)
app.include_router(admin_ops.router)
app.include_router(gate.router)
app.include_router(desk.router)
app.add_exception_handler(AppError, app_error_handler)
app.add_exception_handler(RequestValidationError, validation_error_handler)
