from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.schemas.workspace import WorkspaceRead
from app.services import workspace as workspace_service

router = APIRouter(prefix="/workspaces", tags=["workspaces"])

DbSession = Annotated[AsyncSession, Depends(get_db)]


@router.post("", response_model=WorkspaceRead, status_code=status.HTTP_201_CREATED)
async def create_workspace(db: DbSession) -> WorkspaceRead:
    """Create a new workspace and return its join code."""
    return await workspace_service.create_workspace(db)


@router.get("/{code}", response_model=WorkspaceRead)
async def get_workspace(code: str, db: DbSession) -> WorkspaceRead:
    """Look up a workspace by its join code."""
    workspace = await workspace_service.get_workspace_by_code(db, code.lower())
    if workspace is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Workspace not found")
    return workspace
