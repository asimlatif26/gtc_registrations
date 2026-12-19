"""Event logos (CDA, HEC, QAU) for the public website, served small from storage (official files are not in git)."""

import io

import pytest
from PIL import Image

from tests.logo_factory import make_png


@pytest.fixture
def blobs(monkeypatch):
    from app.routers import public
    from app.services import storage

    data = {"event-logos/hec.png": make_png(size=1200)}

    def get(key):
        if key not in data:
            raise FileNotFoundError(key)
        return data[key]

    monkeypatch.setattr(storage, "get", get)
    public._event_logo.cache_clear()
    yield data
    public._event_logo.cache_clear()


def test_event_logo_resized_and_cacheable(client, blobs):
    r = client.get("/public/event-logos/hec.webp")
    assert r.status_code == 200 and r.headers["content-type"] == "image/webp"
    assert "max-age" in r.headers["cache-control"]
    im = Image.open(io.BytesIO(r.content))
    assert max(im.size) == 320 and im.mode == "RGBA"  # transparency kept


def test_event_logo_unknown_or_missing(client, blobs):
    assert client.get("/public/event-logos/evil.webp").status_code == 404  # only the three event logos
    assert client.get("/public/event-logos/cda.webp").status_code == 404  # not loaded into storage yet
