"""
app/infrastructure/repositories/audit_repository.py — Audit log data access.
"""
import uuid
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.models.audit import AuditLog


class AuditRepository:
    """Append-only audit log operations."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def write(
        self,
        request_id: uuid.UUID,
        user_id: uuid.UUID | None,
        role: str | None,
        endpoint: str,
        method: str,
        ip_address: str | None,
        status: str,
        response_code: int,
        access_type: str = "NORMAL",
        student_id: uuid.UUID | None = None,
    ) -> None:
        """Write a new audit log entry (append-only — never update or delete)."""
        log = AuditLog(
            request_id=request_id,
            user_id=user_id,
            role=role,
            endpoint=endpoint,
            method=method,
            student_id=student_id,
            ip_address=ip_address,
            status=status,
            response_code=response_code,
            access_type=access_type,
        )
        self.db.add(log)
        await self.db.flush()
