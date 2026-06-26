"""
app/domain/models/access_override.py — Exception access override model.
"""
import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class AccessOverride(Base):
    """
    Grants a professor access to a specific student outside their normal
    subject-level authorization. Always has an expiry date.
    """
    __tablename__ = "access_overrides"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    professor_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    student_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("students.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    granted_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True
    )
    granted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    expiry_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    professor: Mapped["User"] = relationship(  # type: ignore[name-defined]
        "User", foreign_keys=[professor_id]
    )
    student: Mapped["Student"] = relationship(  # type: ignore[name-defined]
        "Student", back_populates="access_overrides"
    )
    granted_by_user: Mapped["User"] = relationship(  # type: ignore[name-defined]
        "User", foreign_keys=[granted_by]
    )
