"""Import every model here so Alembic and Base.metadata can see all tables."""

from app.models.workspace import Workspace

__all__ = ["Workspace"]
