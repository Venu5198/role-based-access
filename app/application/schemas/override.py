"""
app/application/schemas/override.py — Access override request/response schemas.
"""
import uuid
from datetime import datetime

from pydantic import BaseModel, Field, field_validator


class CreateOverrideRequest(BaseModel):
    """POST /v1/access-overrides — Admin only."""
    professor_id: uuid.UUID
    student_id: uuid.UUID
    reason: str = Field(..., min_length=10, max_length=1000)
    expiry_date: datetime

    @field_validator("expiry_date", mode="after")
    @classmethod
    def expiry_must_be_future(cls, v: datetime) -> datetime:
        from datetime import UTC
        if v <= datetime.now(UTC):
            raise ValueError("Expiry date must be in the future.")
        return v


class OverrideResponse(BaseModel):
    """Override record response."""
    id: uuid.UUID
    professor_id: uuid.UUID
    student_id: uuid.UUID
    reason: str
    granted_by: uuid.UUID | None
    granted_at: datetime
    expiry_date: datetime
    is_active: bool

    model_config = {"from_attributes": True}


# ── Role/Permission Management ────────────────────────────────────────────────

class AssignRoleRequest(BaseModel):
    """POST /v1/users/{id}/role"""
    role_name: str


class GrantPermissionRequest(BaseModel):
    """POST /v1/users/{id}/permissions"""
    permission_codes: list[str] = Field(..., min_length=1)


class RoleResponse(BaseModel):
    id: int
    name: str
    description: str | None = None
    permissions: list[str] = []

    model_config = {"from_attributes": True}


class PermissionResponse(BaseModel):
    id: int
    code: str
    description: str | None = None

    model_config = {"from_attributes": True}
