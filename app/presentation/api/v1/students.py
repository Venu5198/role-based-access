"""
app/presentation/api/v1/students.py — Student CRUD API endpoints.

Authorization is enforced at two levels:
  1. Role-level: Depends(require_roles(...)) prevents unauthorized access
  2. Service-level: StudentService runs Subject + Override + Field filter
"""
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.schemas.student import (
    CreateStudentRequest,
    PaginatedStudentResponse,
    StudentListParams,
    UpdateStudentRequest,
)
from app.application.services.student_service import StudentService
from app.core.dependencies import UserContext, require_roles
from app.core.dependencies import get_current_user
from app.database import get_db
from app.domain.enums import RoleEnum
from app.infrastructure.repositories.audit_repository import AuditRepository
from app.infrastructure.repositories.override_repository import OverrideRepository
from app.infrastructure.repositories.student_repository import StudentRepository

router = APIRouter(prefix="/v1/students", tags=["Students"])

# All roles can list/view (field filter handles restriction)
_ALL_STAFF_ROLES = (
    RoleEnum.PROFESSOR,
    RoleEnum.ASSISTANT_PROFESSOR,
    RoleEnum.PRINCIPAL,
    RoleEnum.HOD,
    RoleEnum.DEAN,
    RoleEnum.CHAIRMAN,
    RoleEnum.ADMIN,
)


def _get_student_service(db: AsyncSession) -> StudentService:
    return StudentService(
        student_repo=StudentRepository(db),
        override_repo=OverrideRepository(db),
        audit_repo=AuditRepository(db),
    )


def _get_request_id(request: Request) -> uuid.UUID:
    return uuid.UUID(str(getattr(request.state, "request_id", uuid.uuid4())))


def _get_ip(request: Request) -> str | None:
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else None


# ── GET /v1/students ──────────────────────────────────────────────────────────

@router.get(
    "",
    summary="List students (paginated, filtered, searchable)",
    responses={
        200: {"description": "Paginated student list (field-filtered per role)"},
        401: {"description": "Not authenticated"},
        403: {"description": "Insufficient role"},
    },
)
async def list_students(
    request: Request,
    current_user: Annotated[UserContext, Depends(require_roles(*_ALL_STAFF_ROLES))],
    db: Annotated[AsyncSession, Depends(get_db)],
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    search: str | None = Query(None),
    course: str | None = Query(None),
    year: int | None = Query(None),
    sort_by: str = Query("name"),
    sort_dir: str = Query("asc"),
) -> PaginatedStudentResponse:
    service = _get_student_service(db)
    params = StudentListParams(
        page=page, size=size, search=search, course=course,
        year=year, sort_by=sort_by, sort_dir=sort_dir,
    )
    return await service.list_students(
        params=params,
        user=current_user,
        request_id=_get_request_id(request),
        ip_address=_get_ip(request),
    )


# ── GET /v1/students/{id} ─────────────────────────────────────────────────────

@router.get(
    "/{student_id}",
    summary="Get student by ID (field-filtered per role)",
    responses={
        200: {"description": "Student record (filtered to caller's permissions)"},
        401: {"description": "Not authenticated"},
        403: {"description": "Subject access denied — contact admin"},
        404: {"description": "Student not found"},
    },
)
async def get_student(
    student_id: uuid.UUID,
    request: Request,
    current_user: Annotated[UserContext, Depends(require_roles(*_ALL_STAFF_ROLES))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict:
    service = _get_student_service(db)
    return await service.get_student(
        student_id=student_id,
        user=current_user,
        request_id=_get_request_id(request),
        ip_address=_get_ip(request),
    )


# ── POST /v1/students ─────────────────────────────────────────────────────────

@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    summary="Create a new student (Admin only)",
    responses={
        201: {"description": "Student created"},
        401: {"description": "Not authenticated"},
        403: {"description": "Admin role required"},
        409: {"description": "Student code already exists"},
    },
)
async def create_student(
    data: CreateStudentRequest,
    request: Request,
    current_user: Annotated[UserContext, Depends(require_roles(RoleEnum.ADMIN))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict:
    service = _get_student_service(db)
    return await service.create_student(
        data=data,
        user=current_user,
        request_id=_get_request_id(request),
        ip_address=_get_ip(request),
    )


# ── PUT /v1/students/{id} ─────────────────────────────────────────────────────

@router.put(
    "/{student_id}",
    summary="Update student record (Admin only)",
    responses={
        200: {"description": "Student updated"},
        404: {"description": "Student not found"},
        403: {"description": "Admin role required"},
    },
)
async def update_student(
    student_id: uuid.UUID,
    data: UpdateStudentRequest,
    request: Request,
    current_user: Annotated[UserContext, Depends(require_roles(RoleEnum.ADMIN))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict:
    service = _get_student_service(db)
    return await service.update_student(
        student_id=student_id,
        data=data,
        user=current_user,
        request_id=_get_request_id(request),
        ip_address=_get_ip(request),
    )


# ── DELETE /v1/students/{id} ──────────────────────────────────────────────────

@router.delete(
    "/{student_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Soft-delete student (Admin only)",
    responses={
        204: {"description": "Student deleted"},
        404: {"description": "Student not found"},
        403: {"description": "Admin role required"},
    },
)
async def delete_student(
    student_id: uuid.UUID,
    request: Request,
    current_user: Annotated[UserContext, Depends(require_roles(RoleEnum.ADMIN))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    service = _get_student_service(db)
    await service.delete_student(
        student_id=student_id,
        user=current_user,
        request_id=_get_request_id(request),
        ip_address=_get_ip(request),
    )
