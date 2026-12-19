"""Application settings, read from environment variables (and apps/api/.env locally)."""

from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: Literal["local", "test", "staging", "production"] = "local"

    database_url: str = "postgresql+psycopg://gtc:gtc@localhost:5432/gtc"
    redis_url: str = "redis://localhost:6379/0"

    s3_endpoint_url: str | None = "http://localhost:8333"
    s3_access_key: str = "gtc-local"
    s3_secret_key: str = "gtc-local-secret"  # noqa: S105 - local default only
    s3_region: str = "us-east-1"
    s3_bucket_public: str = "gtc-public"
    s3_bucket_private: str = "gtc-private"

    smtp_host: str = "localhost"
    smtp_port: int = 1025
    mail_from: str = "GTC 2027 <no-reply@gtc.local>"

    # QR signing (docs/QR_SPEC.md). The private key file never leaves the API server.
    qr_signing_kid: str = "gtclocal"
    qr_signing_key_path: Path | None = None
    qr_public_keys_dir: Path | None = None

    # Public site, used in emails and join links.
    public_base_url: str = "http://localhost:3000"
    # "smtp" sends via SMTP_HOST (Mailpit locally); "memory" keeps messages in app.services.notify.OUTBOX (tests).
    email_backend: Literal["smtp", "memory"] = "smtp"

    # Personal ID numbers (PROJECT_RULES.md rule 1): AES-256-GCM key and a separate HMAC key, 32 bytes base64 each.
    # The defaults are for local development only and are refused outside local/test.
    id_enc_key_b64: str = "ZGV2LW9ubHktaWQtZW5jLWtleS0zMi1ieXRlcyEhISE="
    id_hmac_key_b64: str = "ZGV2LW9ubHktaWQtaG1hYy1rZXktMzItYnl0ZXMhISE="
    # Signs the short-lived token an institute applicant gets after email OTP.
    app_token_secret: str = "dev-only-app-token-secret"  # noqa: S105 - local default only
    # Student ID card images (rule 1): AES-256-GCM key, 32 bytes base64. Default refused outside local/test.
    doc_enc_key_b64: str = "ZGV2LW9ubHktZG9jLWVuYy1rZXktMzItYnl0ZXMhISE="
    otp_ttl_minutes: int = 10
    otp_max_attempts: int = 5

    # Institute onboarding (docs/INSTITUTES_AND_FOCAL_PERSONS.md)
    default_seat_quota: int = 50
    # Set false locally to try the application form before event.institute_applications_open_at (24 Dec PKT).
    enforce_application_window: bool = True
    # Set false locally to try student registration before event.registration_opens_at (27 Dec PKT).
    enforce_registration_window: bool = True
    # Local demos only: the gate treats this date (e.g. 2027-01-19) as "today" so cards can be checked before the
    # event. Ignored in production.
    gate_today_override: date | None = None

    # Card rendering (services/card_render.py)
    chrome_path: Path | None = None  # autodetected when unset
    organizer_short_code: str = "QAU"  # K2: organizer's logo shown once when the institute is the organizer
    verify_url_display: str = "gtcconference.pk/verify"  # placeholder until the domain is chosen

    @field_validator("gate_today_override", mode="before")
    @classmethod
    def _blank_is_none(cls, v):
        return v or None

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
