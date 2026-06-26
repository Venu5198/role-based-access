"""
tests/unit/test_subject_authorizer.py — Subject-level authorization unit tests.
"""
import uuid
from datetime import UTC, datetime, timedelta

import pytest

from app.core.exceptions import SubjectAccessDeniedException
from app.core.subject_authorizer import SubjectAuthorizer
from app.domain.enums import RoleEnum

PROFESSOR_ID = uuid.uuid4()
STUDENT_ID = uuid.uuid4()

STUDENT_SUBJECTS = [
    {"name": "Maths", "department": "Maths", "marks": 85.0},
    {"name": "Physics", "department": "Physics", "marks": 78.0},
]


@pytest.fixture
def authorizer():
    return SubjectAuthorizer()


class TestSubjectAuthorizer:
    def test_professor_with_matching_dept_gets_access(self, authorizer):
        access_type = authorizer.authorize(
            role=RoleEnum.PROFESSOR,
            professor_id=PROFESSOR_ID,
            professor_department="Maths",
            student_id=STUDENT_ID,
            student_subjects=STUDENT_SUBJECTS,
            overrides=[],
        )
        assert access_type == "NORMAL"

    def test_professor_with_non_matching_dept_denied(self, authorizer):
        with pytest.raises(SubjectAccessDeniedException):
            authorizer.authorize(
                role=RoleEnum.PROFESSOR,
                professor_id=PROFESSOR_ID,
                professor_department="Social",
                student_id=STUDENT_ID,
                student_subjects=STUDENT_SUBJECTS,
                overrides=[],
            )

    def test_professor_with_valid_override_gets_access(self, authorizer):
        overrides = [
            {
                "professor_id": PROFESSOR_ID,
                "student_id": STUDENT_ID,
                "is_active": True,
                "expiry_date": datetime.now(UTC) + timedelta(days=1),
            }
        ]
        access_type = authorizer.authorize(
            role=RoleEnum.PROFESSOR,
            professor_id=PROFESSOR_ID,
            professor_department="Social",  # No subject match
            student_id=STUDENT_ID,
            student_subjects=STUDENT_SUBJECTS,
            overrides=overrides,
        )
        assert access_type == "OVERRIDE"

    def test_professor_with_expired_override_denied(self, authorizer):
        overrides = [
            {
                "professor_id": PROFESSOR_ID,
                "student_id": STUDENT_ID,
                "is_active": True,
                "expiry_date": datetime.now(UTC) - timedelta(days=1),  # Expired
            }
        ]
        with pytest.raises(SubjectAccessDeniedException):
            authorizer.authorize(
                role=RoleEnum.PROFESSOR,
                professor_id=PROFESSOR_ID,
                professor_department="Social",
                student_id=STUDENT_ID,
                student_subjects=STUDENT_SUBJECTS,
                overrides=overrides,
            )

    def test_principal_does_not_need_subject_check(self, authorizer):
        """Roles outside SUBJECT_RESTRICTED_ROLES must not require subject authorization."""
        access_type = authorizer.authorize(
            role=RoleEnum.PRINCIPAL,
            professor_id=PROFESSOR_ID,
            professor_department=None,
            student_id=STUDENT_ID,
            student_subjects=[],  # Empty — shouldn't matter
            overrides=[],
        )
        assert access_type == "NORMAL"

    def test_exception_message_contains_student_id(self, authorizer):
        """403 error message must contain the student ID for user guidance."""
        with pytest.raises(SubjectAccessDeniedException) as exc_info:
            authorizer.authorize(
                role=RoleEnum.PROFESSOR,
                professor_id=PROFESSOR_ID,
                professor_department="Social",
                student_id=STUDENT_ID,
                student_subjects=STUDENT_SUBJECTS,
                overrides=[],
            )
        assert str(STUDENT_ID) in exc_info.value.detail
        assert "Contact admin" in exc_info.value.detail
