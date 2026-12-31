import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, Field, StringConstraints, field_validator

from app.core.limits import SENDER_MAX, TEXT_MAX
from app.core.text import clean_text
from app.schemas.room import check_expiry, clean_label

Sender = Annotated[
    str,
    BeforeValidator(clean_label),
    StringConstraints(strip_whitespace=True, min_length=1, max_length=SENDER_MAX),
]


def _clean_text(value: object) -> object:
    return clean_text(value) if isinstance(value, str) else value


class TextItemCreate(BaseModel):
    text: Annotated[str, BeforeValidator(_clean_text), Field(min_length=1, max_length=TEXT_MAX)]
    sender: Sender
    expires_in: int
    batch_id: uuid.UUID | None = None  # shared together with the items carrying the same id

    _check_expiry = field_validator("expires_in")(check_expiry)

    @field_validator("text")
    @classmethod
    def not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must not be blank")
        return value

class TextItemUpdate(BaseModel):
    text: Annotated[str, BeforeValidator(_clean_text), Field(min_length=1, max_length=TEXT_MAX)]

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
    batch_id: uuid.UUID | None
    created_at: datetime
    expires_at: datetime
    # Relative to whoever is asking:
    mine: bool  # shared from this device
    can_delete: bool  # their own item, or they own the room
    can_edit: bool  # only the original author can edit their own text
