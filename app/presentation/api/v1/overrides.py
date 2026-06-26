"""
app/presentation/api/v1/overrides.py — Access override and role management endpoints.
All endpoints restricted to Admin role.
"""
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.schemas.override import (
    AssignRoleRequest,
    CreateOverrideRequest,
    GrantPermissionRequest,
    OverrideResponse,
    PermissionResponse,
    RoleResponse,
)
from app.application.services.override_service import OverrideService
from app.core.dependencies import UserContext, require_roles
from app.core.exceptions import (
    RoleNotFoundException,
    UserNotFoundException,
)
from app.database import get_db
from app.domain.enums import RoleEnum
from app.infrastructure.repositories.override_repository import OverrideRepository
from app.infrastructure.repositories.role_repository import RoleRepository
from app.infrastructure.repositories.user_repository import UserRepository

router = APIRouter(prefix="/v1", tags=["Admin — Overrides & Roles"])

_admin_only = require_roles(RoleEnum.ADMIN)


def _get_override_service(db: AsyncSession) -> OverrideService:
    return OverrideService(
        override_repo=OverrideRepository(db),
        user_repo=UserRepository(db),
    )


# ── Access Overrides ──────────────────────────────────────────────────────────

@router.post(
    "/access-overrides",
    response_model=OverrideResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create an access override for a professor (Admin only)",
)
async def create_override(
    data: CreateOverrideRequest,
    current_user: Annotated[UserContext, Depends(_admin_only)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> OverrideResponse:
    service = _get_override_service(db)
    return await service.create_override(data=data, admin_user=current_user)


@router.get(
    "/access-overrides",
    response_model=list[OverrideResponse],
    summary="List all access overrides (Admin only)",
)
async def list_overrides(
    current_user: Annotated[UserContext, Depends(_admin_only)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[OverrideResponse]:
    service = _get_override_service(db)
    return await service.list_overrides()


@router.delete(
    "/access-overrides/{override_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete an access override (Admin only)",
)
async def delete_override(
    override_id: uuid.UUID,
    current_user: Annotated[UserContext, Depends(_admin_only)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    service = _get_override_service(db)
    await service.delete_override(override_id=override_id, admin_user=current_user)


# ── Roles & Permissions ───────────────────────────────────────────────────────

@router.get(
    "/roles",
    response_model=list[RoleResponse],
    summary="List all roles and their permissions (Admin only)",
)
async def list_roles(
    current_user: Annotated[UserContext, Depends(_admin_only)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[RoleResponse]:
    repo = RoleRepository(db)
    roles = await repo.get_all_roles()
    result = []
    for role in roles:
        perms = [rp.permission.code for rp in role.role_permissions if rp.permission]
        result.append(RoleResponse(id=role.id, name=role.name, description=role.description, permissions=perms))
    return result


@router.get(
    "/permissions",
    response_model=list[PermissionResponse],
    summary="List all permission codes (Admin only)",
)
async def list_permissions(
    current_user: Annotated[UserContext, Depends(_admin_only)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[PermissionResponse]:
    repo = RoleRepository(db)
    permissions = await repo.get_all_permissions()
    return [PermissionResponse.model_validate(p) for p in permissions]


@router.post(
    "/users/{user_id}/role",
    summary="Assign a role to a user (Admin only)",
)
async def assign_role(
    user_id: uuid.UUID,
    data: AssignRoleRequest,
    current_user: Annotated[UserContext, Depends(_admin_only)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict:
    user_repo = UserRepository(db)
    role_repo = RoleRepository(db)

    user = await user_repo.get_by_id(user_id)
    if not user:
        raise UserNotFoundException()

    role = await role_repo.get_role_by_name(data.role_name)
    if not role:
        raise RoleNotFoundException(detail=f"Role '{data.role_name}' not found.")

    await role_repo.assign_role_to_user(user_id, role.id, current_user.user_id)
    return {"message": f"Role '{data.role_name}' assigned to user {user_id}."}


@router.post(
    "/users/{user_id}/permissions",
    summary="Grant permissions to a user (Admin only)",
)
async def grant_permissions(
    user_id: uuid.UUID,
    data: GrantPermissionRequest,
    current_user: Annotated[UserContext, Depends(_admin_only)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict:
    user_repo = UserRepository(db)
    role_repo = RoleRepository(db)

    user = await user_repo.get_by_id(user_id)
    if not user:
        raise UserNotFoundException()

    granted = []
    for code in data.permission_codes:
        perm = await role_repo.get_permission_by_code(code)
        if perm:
            await role_repo.grant_permission_to_user(user_id, perm.id, current_user.user_id)
            granted.append(code)

    return {"message": f"Permissions granted: {granted}"}
