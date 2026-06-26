"""
tests/unit/test_field_filter.py — Field-level authorization engine unit tests.

These tests verify the core security property:
  - Each role only receives its authorized fields
  - No role receives more fields than permitted
  - Individual permissions correctly unlock additional fields
"""
import pytest

from app.core.field_filter import FieldFilter
from app.domain.enums import PermissionCode, RoleEnum

FULL_STUDENT = {
    "id": "student-uuid-1",
    "student_code": "STU001",
    "name": "Raju",
    "gender": "Male",
    "blood_group": "A+",
    "course": "MPC",
    "year": 2024,
    "pass_fail": "Pass",
    "bank_account": "4343,HDFC,HYD",
    "fee": 30000.0,
    "discount": 15.0,
    "subjects": [
        {"name": "Maths", "department": "Maths", "marks": 85.0},
        {"name": "Physics", "department": "Physics", "marks": 78.0},
        {"name": "Chemistry", "department": "Chemistry", "marks": 91.0},
    ],
}


@pytest.fixture
def filter_engine():
    return FieldFilter()


class TestProfessorFieldFilter:
    def test_professor_gets_only_own_subject(self, filter_engine):
        result = filter_engine.apply(
            student_data=FULL_STUDENT,
            role=RoleEnum.PROFESSOR,
            extra_permissions=[],
            department_name="Maths",
        )
        assert "id" in result
        assert "name" in result
        assert result["subject"] == "Maths"
        assert result["result"] == "Pass"

    def test_professor_does_not_get_sensitive_fields(self, filter_engine):
        result = filter_engine.apply(
            student_data=FULL_STUDENT,
            role=RoleEnum.PROFESSOR,
            extra_permissions=[],
            department_name="Maths",
        )
        assert "bank_account" not in result
        assert "blood_group" not in result
        assert "fee" not in result
        assert "discount" not in result
        assert "gender" not in result

    def test_professor_does_not_get_other_subjects(self, filter_engine):
        """Professor of Maths must NOT see Physics/Chemistry marks."""
        result = filter_engine.apply(
            student_data=FULL_STUDENT,
            role=RoleEnum.PROFESSOR,
            extra_permissions=[],
            department_name="Maths",
        )
        # Should not contain a full subjects list
        assert "subjects" not in result


class TestPrincipalFieldFilter:
    def test_principal_gets_academic_fields(self, filter_engine):
        result = filter_engine.apply(
            student_data=FULL_STUDENT,
            role=RoleEnum.PRINCIPAL,
            extra_permissions=[],
        )
        assert "id" in result
        assert "name" in result
        assert "gender" in result
        assert "course" in result
        assert "subjects" in result
        assert "marks" in result or "subjects" in result
        assert "year" in result

    def test_principal_does_not_get_bank_account(self, filter_engine):
        result = filter_engine.apply(
            student_data=FULL_STUDENT,
            role=RoleEnum.PRINCIPAL,
            extra_permissions=[],
        )
        assert "bank_account" not in result

    def test_principal_with_bank_permission_gets_bank_account(self, filter_engine):
        """Admin can grant bank_account permission individually to Principal."""
        result = filter_engine.apply(
            student_data=FULL_STUDENT,
            role=RoleEnum.PRINCIPAL,
            extra_permissions=[PermissionCode.VIEW_BANK_ACCOUNT],
        )
        assert "bank_account" in result
        assert result["bank_account"] == "4343,HDFC,HYD"


class TestChairmanFieldFilter:
    def test_chairman_gets_fee_and_discount(self, filter_engine):
        result = filter_engine.apply(
            student_data=FULL_STUDENT,
            role=RoleEnum.CHAIRMAN,
            extra_permissions=[],
        )
        assert "fee" in result
        assert "discount" in result

    def test_chairman_does_not_get_bank_account(self, filter_engine):
        result = filter_engine.apply(
            student_data=FULL_STUDENT,
            role=RoleEnum.CHAIRMAN,
            extra_permissions=[],
        )
        assert "bank_account" not in result


class TestAdminFieldFilter:
    def test_admin_gets_all_fields(self, filter_engine):
        result = filter_engine.apply(
            student_data=FULL_STUDENT,
            role=RoleEnum.ADMIN,
            extra_permissions=[],
        )
        assert "bank_account" in result
        assert "blood_group" in result
        assert "fee" in result
        assert "discount" in result
        assert "gender" in result

    def test_admin_bank_account_value_correct(self, filter_engine):
        result = filter_engine.apply(
            student_data=FULL_STUDENT,
            role=RoleEnum.ADMIN,
            extra_permissions=[],
        )
        assert result["bank_account"] == "4343,HDFC,HYD"
