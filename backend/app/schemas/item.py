import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints, field_validator

from app.core.limits import SENDER_MAX, TEXT_MAX
from app.schemas.room import check_expiry

Sender = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=SENDER_MAX)]


class TextItemCreate(BaseModel):
    text: Annotated[str, Field(min_length=1, max_length=TEXT_MAX)]
    sender: Sender
    expires_in: int

    _check_expiry = field_validator("expires_in")(check_expiry)

    @field_validator("text")
    @classmethod
    def not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must not be blank")
        return value


class FileInfo(BaseModel):
    name: str
    size: int
    content_type: str | None


class ItemOut(BaseModel):
    id: uuid.UUID
    kind: Literal["text", "file"]
    sender: str
    text: str | None
    file: FileInfo | None
    created_at: datetime
    expires_at: datetime
