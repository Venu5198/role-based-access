"""
app/domain/models/department.py — Department and user-department junction models.
"""
import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Department(Base):
    __tablename__ = "departments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    code: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)

    subjects: Mapped[list["Subject"]] = relationship(  # type: ignore[name-defined]
        "Subject", back_populates="department"
    )
    user_departments: Mapped[list["UserDepartment"]] = relationship(
        "UserDepartment", back_populates="department"
    )

    def __repr__(self) -> str:
        return f"<Department id={self.id} name={self.name}>"


class UserDepartment(Base):
    __tablename__ = "user_departments"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    department_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("departments.id", ondelete="CASCADE"), primary_key=True
    )

    user: Mapped["User"] = relationship(  # type: ignore[name-defined]
        "User", back_populates="user_departments"
    )
    department: Mapped["Department"] = relationship("Department", back_populates="user_departments", lazy="selectin")
