"""
app/infrastructure/repositories/role_repository.py — Role/Permission data access.
"""
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.domain.models.role import (
    Permission,
    Role,
    RolePermission,
    UserPermission,
    UserRole,
)
from app.domain.models.department import Department, UserDepartment
from app.domain.models.user import User


class RoleRepository:
    """Database operations for roles, permissions, and user-role assignments."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get_all_roles(self) -> list[Role]:
        result = await self.db.execute(
            select(Role).options(selectinload(Role.role_permissions)
                                .selectinload(RolePermission.permission))
        )
        return list(result.scalars().all())

    async def get_role_by_name(self, name: str) -> Role | None:
        result = await self.db.execute(
            select(Role).where(Role.name == name)
        )
        return result.scalar_one_or_none()

    async def get_all_permissions(self) -> list[Permission]:
        result = await self.db.execute(select(Permission).order_by(Permission.code))
        return list(result.scalars().all())

    async def get_permission_by_code(self, code: str) -> Permission | None:
        result = await self.db.execute(
            select(Permission).where(Permission.code == code)
        )
        return result.scalar_one_or_none()

    async def assign_role_to_user(
        self,
        user_id: uuid.UUID,
        role_id: int,
        assigned_by: uuid.UUID,
    ) -> UserRole:
        """Assign a role to a user. Idempotent — no error if already assigned."""
        existing = await self.db.execute(
            select(UserRole).where(
                UserRole.user_id == user_id, UserRole.role_id == role_id
            )
        )
        record = existing.scalar_one_or_none()
        if record is None:
            record = UserRole(
                user_id=user_id, role_id=role_id, assigned_by=assigned_by
            )
            self.db.add(record)
            await self.db.flush()
        return record

    async def grant_permission_to_user(
        self,
        user_id: uuid.UUID,
        permission_id: int,
        granted_by: uuid.UUID,
    ) -> UserPermission:
        existing = await self.db.execute(
            select(UserPermission).where(
                UserPermission.user_id == user_id,
                UserPermission.permission_id == permission_id,
            )
        )
        record = existing.scalar_one_or_none()
        if record is None:
            record = UserPermission(
                user_id=user_id,
                permission_id=permission_id,
                granted_by=granted_by,
            )
            self.db.add(record)
            await self.db.flush()
        return record

    async def get_user_effective_permissions(
        self, user_id: uuid.UUID, role_name: str
    ) -> list[str]:
        """
        Returns all permission codes for a user, combining:
          1. Role-level permissions (from role_permissions table)
          2. Individual user-level permissions (from user_permissions table)
        """
        # Role permissions
        role_result = await self.db.execute(
            select(Permission.code)
            .join(RolePermission, RolePermission.permission_id == Permission.id)
            .join(Role, Role.id == RolePermission.role_id)
            .join(UserRole, UserRole.role_id == Role.id)
            .where(UserRole.user_id == user_id)
        )
        role_perms = {row[0] for row in role_result.all()}

        # Individual permissions
        user_result = await self.db.execute(
            select(Permission.code)
            .join(UserPermission, UserPermission.permission_id == Permission.id)
            .where(UserPermission.user_id == user_id)
        )
        user_perms = {row[0] for row in user_result.all()}

        return list(role_perms | user_perms)

    async def get_user_department(self, user_id: uuid.UUID) -> Department | None:
        result = await self.db.execute(
            select(Department)
            .join(UserDepartment, UserDepartment.department_id == Department.id)
            .where(UserDepartment.user_id == user_id)
        )
        return result.scalar_one_or_none()
