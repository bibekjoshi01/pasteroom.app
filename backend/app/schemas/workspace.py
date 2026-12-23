"""API request/response shapes. Kept separate from ORM models on purpose:
the database layout and the public API contract should be free to change independently."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class WorkspaceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)  # allow building from ORM objects

    code: str
    created_at: datetime
