"""
app/application/services/override_service.py — Access override business logic.
"""
import uuid
from datetime import UTC, datetime

import structlog

from app.application.schemas.override import CreateOverrideRequest, OverrideResponse
from app.core.dependencies import UserContext
from app.core.exceptions import (
    OverrideAlreadyExistsException,
    OverrideNotFoundException,
    UserNotFoundException,
)
from app.infrastructure.repositories.override_repository import OverrideRepository
from app.infrastructure.repositories.user_repository import UserRepository

logger = structlog.get_logger(__name__)


class OverrideService:
    """Business logic for admin-managed access overrides."""

    def __init__(
        self,
        override_repo: OverrideRepository,
        user_repo: UserRepository,
    ) -> None:
        self.override_repo = override_repo
        self.user_repo = user_repo

    async def create_override(
        self,
        data: CreateOverrideRequest,
        admin_user: UserContext,
    ) -> OverrideResponse:
        # Verify professor exists
        professor = await self.user_repo.get_by_id(data.professor_id)
        if professor is None:
            raise UserNotFoundException(detail="Professor not found.")

        # Check for duplicate
        if await self.override_repo.exists(data.professor_id, data.student_id):
            raise OverrideAlreadyExistsException()

        override = await self.override_repo.create(
            professor_id=data.professor_id,
            student_id=data.student_id,
            reason=data.reason,
            granted_by=admin_user.user_id,
            expiry_date=data.expiry_date,
        )

        logger.info(
            "override.created",
            override_id=str(override.id),
            professor_id=str(data.professor_id),
            student_id=str(data.student_id),
            by=str(admin_user.user_id),
        )
        return OverrideResponse.model_validate(override)

    async def list_overrides(self) -> list[OverrideResponse]:
        overrides = await self.override_repo.get_all()
        return [OverrideResponse.model_validate(o) for o in overrides]

    async def delete_override(
        self,
        override_id: uuid.UUID,
        admin_user: UserContext,
    ) -> None:
        override = await self.override_repo.get_by_id(override_id)
        if override is None:
            raise OverrideNotFoundException()

        await self.override_repo.delete(override)
        logger.info(
            "override.deleted",
            override_id=str(override_id),
            by=str(admin_user.user_id),
        )
