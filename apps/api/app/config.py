"""Application settings, read from environment variables (and apps/api/.env locally)."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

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

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
