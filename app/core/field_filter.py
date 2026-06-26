"""
app/core/field_filter.py — Field-level authorization engine.

This module is the heart of field-level security. It determines
which fields of a student record a user is allowed to see based on
their role and individual permissions.

Design:
  - ROLE_ALLOWED_FIELDS: maps each role to its default visible fields.
  - apply(): takes a full student dict and strips unauthorized fields.
  - Professors receive only their own subject's data (subject filtering
    is handled by SubjectAuthorizer before this function is called).
"""
from typing import Any

from app.domain.enums import PermissionCode, RoleEnum, SUBJECT_RESTRICTED_ROLES

# Fields visible per role (additive model — only listed fields are returned)
ROLE_ALLOWED_FIELDS: dict[RoleEnum, set[str]] = {
    RoleEnum.PROFESSOR: {
        "id", "name", "subject", "result",
    },
    RoleEnum.ASSISTANT_PROFESSOR: {
        "id", "name", "subject", "result",
    },
    RoleEnum.PRINCIPAL: {
        "id", "name", "gender", "course", "subjects", "marks",
        "pass_fail", "year",
    },
    RoleEnum.HOD: {
        "id", "name", "gender", "course", "subjects", "marks",
        "pass_fail", "year",
    },
    RoleEnum.DEAN: {
        "id", "name", "gender", "course", "subjects", "marks",
        "pass_fail", "year",
    },
    RoleEnum.CHAIRMAN: {
        "id", "name", "gender", "course", "subjects", "marks",
        "pass_fail", "year", "fee", "discount",
    },
    RoleEnum.ADMIN: {
        "id", "name", "gender", "blood_group", "course", "subjects",
        "marks", "pass_fail", "year", "bank_account", "fee", "discount",
        "student_code", "created_at", "updated_at",
    },
}

# Permission codes that unlock extra fields beyond role defaults
PERMISSION_UNLOCKED_FIELDS: dict[PermissionCode, set[str]] = {
    PermissionCode.VIEW_BANK_ACCOUNT: {"bank_account"},
    PermissionCode.VIEW_STUDENT_BLOOD_GROUP: {"blood_group"},
    PermissionCode.VIEW_FEE: {"fee"},
    PermissionCode.VIEW_DISCOUNT: {"discount"},
}


class FieldFilter:
    """
    Filters a student record to only expose fields the caller is authorized to see.
    """

    def get_allowed_fields(
        self,
        role: RoleEnum,
        extra_permissions: list[str],
    ) -> set[str]:
        """
        Returns the complete set of fields this role (+ extra permissions) may see.
        """
        allowed = set(ROLE_ALLOWED_FIELDS.get(role, set()))

        # Add fields unlocked by individual user permissions
        for perm_code, unlocked_fields in PERMISSION_UNLOCKED_FIELDS.items():
            if perm_code in extra_permissions:
                allowed |= unlocked_fields

        return allowed

    def apply(
        self,
        student_data: dict[str, Any],
        role: RoleEnum,
        extra_permissions: list[str],
        department_name: str | None = None,
    ) -> dict[str, Any]:
        """
        Filters a student record dict to only the fields allowed for this role.

        For subject-restricted roles (Professor/AssistantProfessor):
          - Returns only the subject matching the professor's department
          - 'subject' and 'result' instead of full subjects/marks list

        Args:
            student_data: Full student record as dict
            role: The caller's role
            extra_permissions: Permission codes granted individually to this user
            department_name: The professor's department name (for subject filtering)
        """
        allowed_fields = self.get_allowed_fields(role, extra_permissions)
        filtered: dict[str, Any] = {}

        if role in SUBJECT_RESTRICTED_ROLES:
            # Professor/AssistantProfessor: return subject-specific minimal view
            filtered["id"] = student_data.get("id")
            filtered["name"] = student_data.get("name")

            # Find the professor's subject from the student's subjects
            subjects = student_data.get("subjects", [])
            matched_subject = None
            matched_marks = None
            for subj in subjects:
                if (
                    department_name
                    and subj.get("department", "").lower() == department_name.lower()
                ):
                    matched_subject = subj.get("name")
                    matched_marks = subj.get("marks")
                    break

            filtered["subject"] = matched_subject
            filtered["result"] = student_data.get("pass_fail")

        else:
            # All other roles: filter by allowed field set
            for field in allowed_fields:
                if field in student_data:
                    filtered[field] = student_data[field]

        return filtered


# Singleton instance
field_filter = FieldFilter()
