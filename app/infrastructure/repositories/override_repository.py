"""
app/infrastructure/repositories/override_repository.py — Access override data access.
"""
import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.models.access_override import AccessOverride


class OverrideRepository:
    """Database operations for access overrides."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def create(
        self,
        professor_id: uuid.UUID,
        student_id: uuid.UUID,
        reason: str,
        granted_by: uuid.UUID,
        expiry_date: datetime,
    ) -> AccessOverride:
        override = AccessOverride(
            professor_id=professor_id,
            student_id=student_id,
            reason=reason,
            granted_by=granted_by,
            expiry_date=expiry_date,
            is_active=True,
        )
        self.db.add(override)
        await self.db.flush()
        await self.db.refresh(override)
        return override

    async def get_by_id(self, override_id: uuid.UUID) -> AccessOverride | None:
        result = await self.db.execute(
            select(AccessOverride).where(AccessOverride.id == override_id)
        )
        return result.scalar_one_or_none()

    async def get_all(self) -> list[AccessOverride]:
        result = await self.db.execute(
            select(AccessOverride).order_by(AccessOverride.granted_at.desc())
        )
        return list(result.scalars().all())

    async def get_active_overrides_for_professor(
        self, professor_id: uuid.UUID, student_id: uuid.UUID
    ) -> list[AccessOverride]:
        """Fetch active, non-expired overrides for a specific professor-student pair."""
        result = await self.db.execute(
            select(AccessOverride).where(
                AccessOverride.professor_id == professor_id,
                AccessOverride.student_id == student_id,
                AccessOverride.is_active == True,
                AccessOverride.expiry_date > datetime.now(UTC),
            )
        )
        return list(result.scalars().all())

    async def exists(
        self, professor_id: uuid.UUID, student_id: uuid.UUID
    ) -> bool:
        result = await self.db.execute(
            select(AccessOverride.id).where(
                AccessOverride.professor_id == professor_id,
                AccessOverride.student_id == student_id,
            )
        )
        return result.scalar_one_or_none() is not None

    async def delete(self, override: AccessOverride) -> None:
        await self.db.delete(override)
        await self.db.flush()
