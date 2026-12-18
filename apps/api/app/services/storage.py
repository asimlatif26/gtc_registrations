"""S3-compatible object storage client (SeaweedFS locally; provider pending for production)."""

from functools import lru_cache

import boto3
from botocore.client import BaseClient
from botocore.config import Config

from app.config import get_settings


@lru_cache
def get_s3() -> BaseClient:
    s = get_settings()
    return boto3.client(
        "s3",
        endpoint_url=s.s3_endpoint_url,
        aws_access_key_id=s.s3_access_key,
        aws_secret_access_key=s.s3_secret_key,
        region_name=s.s3_region,
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
    )


def ensure_buckets() -> list[str]:
    s, client = get_settings(), get_s3()
    existing = {b["Name"] for b in client.list_buckets().get("Buckets", [])}
    created = []
    for name in (s.s3_bucket_public, s.s3_bucket_private):
        if name not in existing:
            client.create_bucket(Bucket=name)
            created.append(name)
    return created


def put(prefix: str, data: bytes, ext: str) -> str:
    """Store bytes in the private bucket under a random key. Callers re-encode uploads first (rule 10)."""
    import uuid

    key = f"{prefix}/{uuid.uuid4().hex}.{ext}"
    content_type = {"png": "image/png", "jpg": "image/jpeg", "svg": "image/svg+xml"}.get(
        ext, "application/octet-stream"
    )
    get_s3().put_object(Bucket=get_settings().s3_bucket_private, Key=key, Body=data, ContentType=content_type)
    return key


def get(key: str) -> bytes:
    return get_s3().get_object(Bucket=get_settings().s3_bucket_private, Key=key)["Body"].read()


def put_at(key: str, data: bytes, content_type: str = "application/octet-stream") -> str:
    """Store at a fixed key (event logos). Everything personal uses put() with random keys."""
    get_s3().put_object(Bucket=get_settings().s3_bucket_private, Key=key, Body=data, ContentType=content_type)
    return key


def delete(key: str) -> None:
    get_s3().delete_object(Bucket=get_settings().s3_bucket_private, Key=key)
