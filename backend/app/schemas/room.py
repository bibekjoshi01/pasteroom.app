"""API shapes for rooms. Separate from the ORM models on purpose: the database
layout and the public API contract can then change independently."""

from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, StringConstraints, field_validator

from app.core.limits import (
    CODE_PATTERN,
    EXPIRY_CHOICES_SECONDS,
    PASSWORD_MAX,
    PASSWORD_MIN,
    ROOM_NAME_MAX,
)
from app.core.text import clean_line



def clean_label(value: object) -> object:
    """Drop control characters (incl. NUL, which Postgres can't store) from one-line
    labels, and trim them. Trimmed here, not by strip_whitespace: pydantic checks
    min_length before that strips, so "   " would pass as a name."""
    return clean_line(value).strip() if isinstance(value, str) else value


# Order matters: clean and trim first, then check the length of what's left.
RoomName = Annotated[
    str,
    BeforeValidator(clean_label),
    StringConstraints(strip_whitespace=True, min_length=1, max_length=ROOM_NAME_MAX),
]
Password = Annotated[str, Field(min_length=PASSWORD_MIN, max_length=PASSWORD_MAX)]


def normalize_code(value: object) -> object:
    """Accept what people type: any case, stray spaces."""
    return "".join(value.lower().split()) if isinstance(value, str) else value


def check_expiry(value: int) -> int:
    if value not in EXPIRY_CHOICES_SECONDS:
        allowed = ", ".join(str(s) for s in sorted(EXPIRY_CHOICES_SECONDS))
        raise ValueError(f"must be one of: {allowed} (seconds)")
    return value


class RoomCreate(BaseModel):
    name: RoomName
    # Optional: the server generates one when omitted.
    code: Annotated[str, Field(pattern=CODE_PATTERN)] | None = None
    # Omit for a public room.
    password: Password | None = None
    expires_in: int = Field(description="Lifetime in seconds: 300, 1800, 3600, 21600, 43200 or 86400")

    _normalize_code = field_validator("code", mode="before")(normalize_code)
    _check_expiry = field_validator("expires_in")(check_expiry)


class RoomJoin(BaseModel):
    password: Annotated[str, Field(max_length=PASSWORD_MAX)] | None = None


class RoomPublic(BaseModel):
    """What anyone may know about a room. Never includes the password hash."""

    model_config = ConfigDict(from_attributes=True)

    code: str
    name: str
    is_protected: bool
    created_at: datetime
    expires_at: datetime


class RoomSession(BaseModel):
    """Returned after creating or joining: the room plus a token for later requests."""

    room: RoomPublic
    token: str
    is_owner: bool


class RoomSettingsUpdate(BaseModel):
    owner_only: bool  # only the room's creator may share


class RoomSettings(BaseModel):
    """The room's settings, and what the asking member may do."""

    owner_only: bool
    is_owner: bool
