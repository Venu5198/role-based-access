"""
app/domain/models/student.py — Student, Subject, and StudentSubject ORM models.
"""
import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    Boolean,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Subject(Base):
    __tablename__ = "subjects"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    department_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("departments.id"), nullable=True
    )

    __table_args__ = (UniqueConstraint("name", "department_id", name="uq_subject_dept"),)

    department: Mapped["Department"] = relationship(  # type: ignore[name-defined]
        "Department", back_populates="subjects", lazy="selectin"
    )
    student_subjects: Mapped[list["StudentSubject"]] = relationship(
        "StudentSubject", back_populates="subject"
    )

    def __repr__(self) -> str:
        return f"<Subject id={self.id} name={self.name}>"


class Student(Base):
    __tablename__ = "students"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    student_code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    gender: Mapped[str | None] = mapped_column(String(20), nullable=True)
    blood_group: Mapped[str | None] = mapped_column(String(10), nullable=True)
    course: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    year: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    pass_fail: Mapped[str | None] = mapped_column(String(10), nullable=True)

    # Highly sensitive — stored as Fernet-encrypted ciphertext
    bank_account_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)

    fee: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    discount: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)

    # Soft delete
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False)

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True
    )

    # Relationships
    student_subjects: Mapped[list["StudentSubject"]] = relationship(
        "StudentSubject", back_populates="student", lazy="selectin"
    )
    access_overrides: Mapped[list["AccessOverride"]] = relationship(  # type: ignore[name-defined]
        "AccessOverride", back_populates="student"
    )

    def __repr__(self) -> str:
        return f"<Student id={self.id} name={self.name}>"


class StudentSubject(Base):
    __tablename__ = "student_subjects"

    student_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("students.id", ondelete="CASCADE"), primary_key=True
    )
    subject_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("subjects.id", ondelete="CASCADE"), primary_key=True
    )
    marks: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)

    student: Mapped["Student"] = relationship("Student", back_populates="student_subjects")
    subject: Mapped["Subject"] = relationship("Subject", back_populates="student_subjects", lazy="selectin")
