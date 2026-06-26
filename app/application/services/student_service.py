"""
app/application/services/student_service.py — Student business logic.

Orchestrates:
  - SubjectAuthorizer (5-step authorization flow)
  - FieldFilter (field-level response filtering)
  - OverrideRepository (exception-based access)
  - FieldEncryption (bank_account)
  - AuditRepository (audit logging)
"""
import math
import uuid
from typing import Any

import structlog

from app.application.schemas.student import (
    CreateStudentRequest,
    PaginatedStudentResponse,
    StudentListParams,
    UpdateStudentRequest,
)
from app.core.dependencies import UserContext
from app.core.exceptions import StudentNotFoundException
from app.core.field_filter import field_filter
from app.core.subject_authorizer import subject_authorizer
from app.domain.enums import RoleEnum
from app.infrastructure.repositories.audit_repository import AuditRepository
from app.infrastructure.repositories.override_repository import OverrideRepository
from app.infrastructure.repositories.student_repository import StudentRepository
from app.infrastructure.security.field_encryption import field_encryption

logger = structlog.get_logger(__name__)


class StudentService:
    """All student business operations with layered authorization."""

    def __init__(
        self,
        student_repo: StudentRepository,
        override_repo: OverrideRepository,
        audit_repo: AuditRepository,
    ) -> None:
        self.student_repo = student_repo
        self.override_repo = override_repo
        self.audit_repo = audit_repo

    async def get_student(
        self,
        student_id: uuid.UUID,
        user: UserContext,
        request_id: uuid.UUID,
        ip_address: str | None = None,
    ) -> dict[str, Any]:
        """
        Retrieve a single student with full authorization pipeline:
          JWT → Role → Subject → Override → Field Filter
        """
        student = await self.student_repo.get_by_id(student_id)
        if student is None:
            raise StudentNotFoundException()

        # Build student data dict
        student_data = self._student_to_dict(student)

        # Subject-level authorization (for professors)
        access_type = "NORMAL"
        if subject_authorizer.is_subject_restricted(user.role):
            overrides = await self.override_repo.get_active_overrides_for_professor(
                professor_id=user.user_id,
                student_id=student_id,
            )
            override_dicts = [
                {
                    "professor_id": o.professor_id,
                    "student_id": o.student_id,
                    "is_active": o.is_active,
                    "expiry_date": o.expiry_date,
                }
                for o in overrides
            ]
            access_type = subject_authorizer.authorize(
                role=user.role,
                professor_id=user.user_id,
                professor_department=user.department,
                student_id=student_id,
                student_subjects=student_data.get("subjects", []),
                overrides=override_dicts,
            )

        # Field-level filtering
        filtered = field_filter.apply(
            student_data=student_data,
            role=user.role,
            extra_permissions=user.permissions,
            department_name=user.department,
        )

        # Write detailed audit log
        await self.audit_repo.write(
            request_id=request_id,
            user_id=user.user_id,
            role=user.role_name,
            endpoint=f"/v1/students/{student_id}",
            method="GET",
            ip_address=ip_address,
            status="SUCCESS",
            response_code=200,
            access_type=access_type,
            student_id=student_id,
        )

        return filtered

    async def list_students(
        self,
        params: StudentListParams,
        user: UserContext,
        request_id: uuid.UUID,
        ip_address: str | None = None,
    ) -> PaginatedStudentResponse:
        """List students with pagination, filtering, search — field-filtered per role."""
        students, total = await self.student_repo.get_list(
            page=params.page,
            size=params.size,
            search=params.search,
            course=params.course,
            year=params.year,
            sort_by=params.sort_by,
            sort_dir=params.sort_dir,
        )

        filtered_items = []
        for student in students:
            student_data = self._student_to_dict(student)

            # For professors: only return students whose subjects match their dept
            if subject_authorizer.is_subject_restricted(user.role):
                if not subject_authorizer.can_access_by_subject(
                    user.department, student_data.get("subjects", [])
                ):
                    continue  # Skip this student (no override check on list)

            filtered = field_filter.apply(
                student_data=student_data,
                role=user.role,
                extra_permissions=user.permissions,
                department_name=user.department,
            )
            filtered_items.append(filtered)

        await self.audit_repo.write(
            request_id=request_id,
            user_id=user.user_id,
            role=user.role_name,
            endpoint="/v1/students",
            method="GET",
            ip_address=ip_address,
            status="SUCCESS",
            response_code=200,
        )

        return PaginatedStudentResponse(
            items=filtered_items,
            total=total,
            page=params.page,
            size=params.size,
            pages=math.ceil(total / params.size) if total else 0,
        )

    async def create_student(
        self,
        data: CreateStudentRequest,
        user: UserContext,
        request_id: uuid.UUID,
        ip_address: str | None = None,
    ) -> dict[str, Any]:
        """Create a new student (Admin only)."""
        student_dict = data.model_dump(exclude={"subjects", "bank_account"})

        # Encrypt bank account before storage
        if data.bank_account:
            student_dict["bank_account_encrypted"] = field_encryption.encrypt(data.bank_account)

        student_dict["subjects"] = [
            {"subject_id": s.subject_id, "marks": s.marks}
            for s in data.subjects
        ]

        from app.infrastructure.repositories.student_repository import StudentRepository
        student = await self.student_repo.create(student_dict, created_by=user.user_id)

        await self.audit_repo.write(
            request_id=request_id,
            user_id=user.user_id,
            role=user.role_name,
            endpoint="/v1/students",
            method="POST",
            ip_address=ip_address,
            status="SUCCESS",
            response_code=201,
            student_id=student.id,
        )

        logger.info("student.created", student_id=str(student.id), by=str(user.user_id))
        return self._student_to_dict(student)

    async def update_student(
        self,
        student_id: uuid.UUID,
        data: UpdateStudentRequest,
        user: UserContext,
        request_id: uuid.UUID,
        ip_address: str | None = None,
    ) -> dict[str, Any]:
        """Update student record (Admin only)."""
        student = await self.student_repo.get_by_id(student_id)
        if student is None:
            raise StudentNotFoundException()

        update_dict = data.model_dump(exclude_none=True, exclude={"bank_account"})
        if data.bank_account is not None:
            update_dict["bank_account_encrypted"] = field_encryption.encrypt(data.bank_account)

        updated = await self.student_repo.update(student, update_dict)

        await self.audit_repo.write(
            request_id=request_id,
            user_id=user.user_id,
            role=user.role_name,
            endpoint=f"/v1/students/{student_id}",
            method="PUT",
            ip_address=ip_address,
            status="SUCCESS",
            response_code=200,
            student_id=student_id,
        )

        return self._student_to_dict(updated)

    async def delete_student(
        self,
        student_id: uuid.UUID,
        user: UserContext,
        request_id: uuid.UUID,
        ip_address: str | None = None,
    ) -> None:
        """Soft-delete student (Admin only)."""
        student = await self.student_repo.get_by_id(student_id)
        if student is None:
            raise StudentNotFoundException()

        await self.student_repo.soft_delete(student)

        await self.audit_repo.write(
            request_id=request_id,
            user_id=user.user_id,
            role=user.role_name,
            endpoint=f"/v1/students/{student_id}",
            method="DELETE",
            ip_address=ip_address,
            status="SUCCESS",
            response_code=204,
            student_id=student_id,
        )
        logger.info("student.deleted", student_id=str(student_id), by=str(user.user_id))

    # ── Internal Helpers ──────────────────────────────────────────────────

    def _student_to_dict(self, student: Any) -> dict[str, Any]:
        """Convert Student ORM model to a full dict (before field filtering)."""
        subjects = []
        for ss in (student.student_subjects or []):
            dept_name = None
            if ss.subject and ss.subject.department:
                dept_name = ss.subject.department.name
            subjects.append({
                "name": ss.subject.name if ss.subject else None,
                "department": dept_name,
                "marks": float(ss.marks) if ss.marks else None,
            })

        # Decrypt bank account (only used when Admin-level field filter allows it)
        bank_account = None
        if student.bank_account_encrypted:
            try:
                bank_account = field_encryption.decrypt(student.bank_account_encrypted)
            except Exception:
                bank_account = "[DECRYPTION_ERROR]"

        return {
            "id": str(student.id),
            "student_code": student.student_code,
            "name": student.name,
            "gender": student.gender,
            "blood_group": student.blood_group,
            "course": student.course,
            "year": student.year,
            "pass_fail": student.pass_fail,
            "bank_account": bank_account,
            "fee": float(student.fee) if student.fee else None,
            "discount": float(student.discount) if student.discount else None,
            "subjects": subjects,
            "created_at": student.created_at.isoformat() if student.created_at else None,
            "updated_at": student.updated_at.isoformat() if student.updated_at else None,
        }
