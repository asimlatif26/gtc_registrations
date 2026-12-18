"""Import every model here so Alembic autogenerate and the test schema see it."""

from app.models.base import Base
from app.models.event import Category, Event

__all__ = ["Base", "Category", "Event"]
