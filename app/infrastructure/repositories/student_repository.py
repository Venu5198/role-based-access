"""
app/infrastructure/repositories/student_repository.py — Student data access.
"""
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.domain.models.student import Student, StudentSubject, Subject
from app.domain.models.department import Department


class StudentRepository:
    """All database operations for students."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get_by_id(self, student_id: uuid.UUID) -> Student | None:
        result = await self.db.execute(
            select(Student)
            .where(Student.id == student_id, Student.is_deleted == False)
            .options(
                selectinload(Student.student_subjects).selectinload(StudentSubject.subject)
                .selectinload(Subject.department)
            )
        )
        return result.scalar_one_or_none()

    async def get_list(
        self,
        page: int = 1,
        size: int = 20,
        search: str | None = None,
        course: str | None = None,
        year: int | None = None,
        sort_by: str = "name",
        sort_dir: str = "asc",
    ) -> tuple[list[Student], int]:
        """
        Returns paginated list of students with total count.
        Supports search (name/student_code), filtering, and sorting.
        """
        query = (
            select(Student)
            .where(Student.is_deleted == False)
            .options(
                selectinload(Student.student_subjects).selectinload(StudentSubject.subject)
                .selectinload(Subject.department)
            )
        )

        # Search
        if search:
            query = query.where(
                or_(
                    Student.name.ilike(f"%{search}%"),
                    Student.student_code.ilike(f"%{search}%"),
                )
            )

        # Filters
        if course:
            query = query.where(Student.course == course)
        if year:
            query = query.where(Student.year == year)

        # Count (before pagination)
        count_query = select(func.count()).select_from(query.subquery())
        total_result = await self.db.execute(count_query)
        total = total_result.scalar_one()

        # Sorting
        sort_col = getattr(Student, sort_by, Student.name)
        if sort_dir.lower() == "desc":
            sort_col = sort_col.desc()
        query = query.order_by(sort_col)

        # Pagination
        offset = (page - 1) * size
        query = query.offset(offset).limit(size)

        result = await self.db.execute(query)
        return result.scalars().all(), total

    async def create(self, data: dict[str, Any], created_by: uuid.UUID) -> Student:
        subjects_data = data.pop("subjects", [])

        student = Student(**data, created_by=created_by)
        self.db.add(student)
        await self.db.flush()

        # Insert student subjects
        for subj_entry in subjects_data:
            ss = StudentSubject(
                student_id=student.id,
                subject_id=subj_entry["subject_id"],
                marks=subj_entry.get("marks"),
            )
            self.db.add(ss)

        await self.db.flush()
        await self.db.refresh(student)
        return student

    async def update(self, student: Student, data: dict[str, Any]) -> Student:
        for key, value in data.items():
            if hasattr(student, key):
                setattr(student, key, value)
        student.updated_at = datetime.now(UTC)
        await self.db.flush()
        await self.db.refresh(student)
        return student

    async def soft_delete(self, student: Student) -> None:
        student.is_deleted = True
        student.updated_at = datetime.now(UTC)
        await self.db.flush()
