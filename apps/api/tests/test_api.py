from sqlalchemy import select

from app.models import Category, Event


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_public_keys_expose_only_public_halves(client, tmp_path):
    keys = client.get("/public/keys").json()
    assert [k["kid"] for k in keys] == ["gtcunit"]
    assert keys[0]["alg"] == "Ed25519"
    seed = (tmp_path / "gtcunit.ed25519").read_text().strip()
    assert seed not in str(keys)


def test_reference_rows_seeded(db_session):
    cats = {c.code: c for c in db_session.scalars(select(Category))}
    assert set(cats) == {"FP", "ST"}
    assert cats["ST"].uses_seat and not cats["FP"].uses_seat
    event = db_session.scalar(select(Event).where(Event.code == "GTC27"))
    assert event.signing_kid == "gtc27a" and event.is_active
