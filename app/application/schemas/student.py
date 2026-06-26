"""
app/application/schemas/student.py — Student request/response Pydantic models.

Response schemas are role-filtered at the service layer using FieldFilter.
The schemas here represent the maximum possible fields for each scenario.
"""
import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field


class SubjectEntry(BaseModel):
    """A subject with optional marks, as seen by a student record."""
    name: str
    department: str | None = None
    marks: Decimal | None = None

    model_config = {"from_attributes": True}


# ── Request Schemas ────────────────────────────────────────────────────────────

class StudentSubjectInput(BaseModel):
    subject_id: int
    marks: Decimal | None = None


class CreateStudentRequest(BaseModel):
    """POST /v1/students — Admin only."""
    student_code: str = Field(..., min_length=2, max_length=50)
    name: str = Field(..., min_length=2, max_length=255)
    gender: str | None = Field(None, max_length=20)
    blood_group: str | None = Field(None, max_length=10)
    course: str | None = Field(None, max_length=100)
    year: int | None = Field(None, ge=2000, le=2100)
    pass_fail: str | None = Field(None, max_length=10)
    bank_account: str | None = None   # Will be encrypted before storage
    fee: Decimal | None = None
    discount: Decimal | None = None
    subjects: list[StudentSubjectInput] = []

    model_config = {"str_strip_whitespace": True}


class UpdateStudentRequest(BaseModel):
    """PUT /v1/students/{id} — Admin only. All fields optional."""
    name: str | None = Field(None, min_length=2, max_length=255)
    gender: str | None = None
    blood_group: str | None = None
    course: str | None = None
    year: int | None = Field(None, ge=2000, le=2100)
    pass_fail: str | None = None
    bank_account: str | None = None
    fee: Decimal | None = None
    discount: Decimal | None = None

    model_config = {"str_strip_whitespace": True}


# ── Response Schemas (field-filtered at service layer) ─────────────────────────

class StudentResponse(BaseModel):
    """
    Generic student response — actual fields returned depend on caller's role.
    The service layer uses FieldFilter to strip unauthorized fields and returns
    a plain dict; this schema is used for OpenAPI documentation only.
    """
    id: uuid.UUID | None = None
    student_code: str | None = None
    name: str | None = None
    gender: str | None = None
    blood_group: str | None = None
    course: str | None = None
    year: int | None = None
    pass_fail: str | None = None
    bank_account: str | None = None
    fee: Decimal | None = None
    discount: Decimal | None = None
    subjects: list[SubjectEntry] | None = None
    # Professor-specific fields
    subject: str | None = None
    result: str | None = None

    model_config = {"from_attributes": True}


class PaginatedStudentResponse(BaseModel):
    """Paginated list of students."""
    items: list[dict]
    total: int
    page: int
    size: int
    pages: int


# ── Query Parameters ──────────────────────────────────────────────────────────

class StudentListParams(BaseModel):
    page: int = Field(1, ge=1)
    size: int = Field(20, ge=1, le=100)
    search: str | None = None
    course: str | None = None
    year: int | None = None
    sort_by: str = "name"
    sort_dir: str = "asc"
