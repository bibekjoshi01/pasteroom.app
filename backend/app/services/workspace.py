"""Workspace business logic. Routes stay thin and call into here."""

import secrets

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.workspace import Workspace

# Lowercase letters and digits minus look-alikes (0/o, 1/l/i) so codes are easy
# to read aloud or type from another screen.
CODE_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"
CODE_LENGTH = 8
MAX_ATTEMPTS = 5


def generate_code() -> str:
    # `secrets` is cryptographically secure; `random` would make codes guessable.
    return "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))


async def create_workspace(db: AsyncSession) -> Workspace:
    """Create a workspace with a unique code.

    We rely on the database's UNIQUE constraint rather than checking first:
    a "check then insert" has a race window where two requests pick the same code.
    """
    for _ in range(MAX_ATTEMPTS):
        workspace = Workspace(code=generate_code())
        db.add(workspace)
        try:
            await db.commit()
        except IntegrityError:
            await db.rollback()  # code collision: try another one
            continue
        return workspace
    raise RuntimeError("Could not generate a unique workspace code")


async def get_workspace_by_code(db: AsyncSession, code: str) -> Workspace | None:
    result = await db.execute(select(Workspace).where(Workspace.code == code))
    return result.scalar_one_or_none()
