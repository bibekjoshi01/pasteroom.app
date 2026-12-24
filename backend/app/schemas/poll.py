import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, Field, StringConstraints, field_validator

from app.core.limits import POLL_OPTION_MAX, POLL_OPTIONS_MAX, POLL_OPTIONS_MIN, POLL_QUESTION_MAX
from app.schemas.item import Sender
from app.schemas.room import clean_label

Question = Annotated[
    str,
    BeforeValidator(clean_label),
    StringConstraints(strip_whitespace=True, min_length=1, max_length=POLL_QUESTION_MAX),
]
OptionText = Annotated[
    str,
    BeforeValidator(clean_label),
    StringConstraints(strip_whitespace=True, min_length=1, max_length=POLL_OPTION_MAX),
]


class PollCreate(BaseModel):
    # Chosen by the client: sending the same create twice returns the first poll.
    id: uuid.UUID | None = None
    question: Question
    options: Annotated[list[OptionText], Field(min_length=POLL_OPTIONS_MIN, max_length=POLL_OPTIONS_MAX)]
    multiple: bool = False
    sender: Sender

    @field_validator("options")
    @classmethod
    def distinct(cls, options: list[str]) -> list[str]:
        # "Yes" and "yes " would split the vote between two options that mean the same.
        if len({" ".join(o.casefold().split()) for o in options}) != len(options):
            raise ValueError("options must all be different")
        return options


class PollVoteIn(BaseModel):
    """Your whole answer, replacing any earlier one. An empty list takes your vote back."""

    option_ids: Annotated[list[uuid.UUID], Field(max_length=POLL_OPTIONS_MAX)]


class PollOptionOut(BaseModel):
    id: uuid.UUID
    text: str
    votes: int | None  # None while results are hidden from this viewer


class PollOut(BaseModel):
    id: uuid.UUID
    question: str
    multiple: bool
    sender: str
    options: list[PollOptionOut]
    voters: int  # members who voted (percentages are of this)
    my_votes: list[uuid.UUID]
    # Results show once you've voted, to the room's creator, and to everyone after closing.
    results_visible: bool
    closed: bool
    closed_at: datetime | None
    created_at: datetime
    mine: bool
    can_manage: bool  # close or delete it: the room's creator
