"""Create the local buckets: uv run python -m app.scripts.init_storage"""

from app.services.storage import ensure_buckets

if __name__ == "__main__":
    created = ensure_buckets()
    print("created: " + (", ".join(created) if created else "nothing, buckets already exist"))
