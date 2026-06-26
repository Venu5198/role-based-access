"""
app/core/subject_authorizer.py — Subject-level authorization for professors.

Authorization flow for subject-restricted roles:
  1. Get the student's subjects
  2. Get the professor's department
  3. Check if any student subject belongs to the professor's department
  4. If no match → check access_overrides table
  5. If no override → raise SubjectAccessDeniedException
"""
import uuid
from datetime import UTC, datetime

from app.domain.enums import SUBJECT_RESTRICTED_ROLES, RoleEnum
from app.core.exceptions import SubjectAccessDeniedException


class SubjectAuthorizer:
    """
    Determines if a user is authorized to access a specific student record.
    """

    def is_subject_restricted(self, role: RoleEnum) -> bool:
        """Returns True if this role requires subject-level authorization."""
        return role in SUBJECT_RESTRICTED_ROLES

    def can_access_by_subject(
        self,
        professor_department: str | None,
        student_subjects: list[dict],
    ) -> bool:
        """
        Returns True if the professor's department matches any of the student's subjects.
        """
        if not professor_department:
            return False
        prof_dept_lower = professor_department.lower()
        for subj in student_subjects:
            dept = subj.get("department", "")
            if dept and dept.lower() == prof_dept_lower:
                return True
        return False

    def can_access_by_override(
        self,
        professor_id: uuid.UUID,
        student_id: uuid.UUID,
        overrides: list[dict],
    ) -> bool:
        """
        Returns True if an active, non-expired override exists for this
        professor-student pair.
        """
        now = datetime.now(UTC)
        for override in overrides:
            expiry = override.get("expiry_date", now)
            chk_now = now
            if expiry.tzinfo is None:
                chk_now = now.replace(tzinfo=None)
            if (
                str(override.get("professor_id")) == str(professor_id)
                and str(override.get("student_id")) == str(student_id)
                and override.get("is_active", False)
                and expiry > chk_now
            ):
                return True
        return False

    def authorize(
        self,
        role: RoleEnum,
        professor_id: uuid.UUID,
        professor_department: str | None,
        student_id: uuid.UUID,
        student_subjects: list[dict],
        overrides: list[dict],
    ) -> str:
        """
        Full authorization check for subject-restricted roles.
        Returns access_type: "NORMAL" | "OVERRIDE"
        Raises SubjectAccessDeniedException if access is denied.
        """
        if not self.is_subject_restricted(role):
            return "NORMAL"

        # Step 1: Subject match
        if self.can_access_by_subject(professor_department, student_subjects):
            return "NORMAL"

        # Step 2: Override check
        if self.can_access_by_override(professor_id, student_id, overrides):
            return "OVERRIDE"

        # Step 3: Deny
        raise SubjectAccessDeniedException(student_id=str(student_id))


# Singleton instance
subject_authorizer = SubjectAuthorizer()
