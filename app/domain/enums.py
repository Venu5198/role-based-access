"""
app/domain/enums.py — Domain enumerations for roles, permissions, and statuses.
These are the authoritative source of truth for all role/permission codes.
"""
from enum import StrEnum


class RoleEnum(StrEnum):
    """System roles in order of hierarchy (ascending privilege)."""
    PROFESSOR = "Professor"
    ASSISTANT_PROFESSOR = "AssistantProfessor"
    PRINCIPAL = "Principal"
    HOD = "HOD"
    DEAN = "Dean"
    CHAIRMAN = "Chairman"
    ADMIN = "Admin"


class PermissionCode(StrEnum):
    """Granular permission codes stored in the permissions table."""
    # Student field permissions
    VIEW_STUDENT_BASIC = "view_student_basic"          # id, name
    VIEW_STUDENT_GENDER = "view_student_gender"
    VIEW_STUDENT_BLOOD_GROUP = "view_student_blood_group"
    VIEW_STUDENT_COURSE = "view_student_course"
    VIEW_STUDENT_YEAR = "view_student_year"
    VIEW_OWN_SUBJECT = "view_own_subject"
    VIEW_ALL_SUBJECTS = "view_all_subjects"
    VIEW_MARKS = "view_marks"
    VIEW_PASS_FAIL = "view_pass_fail"
    VIEW_BANK_ACCOUNT = "view_bank_account"            # Highly Sensitive
    VIEW_FEE = "view_fee"
    VIEW_DISCOUNT = "view_discount"

    # Student CRUD permissions
    CREATE_STUDENT = "create_student"
    UPDATE_STUDENT = "update_student"
    DELETE_STUDENT = "delete_student"

    # Override permissions
    MANAGE_OVERRIDES = "manage_overrides"

    # User management
    MANAGE_USERS = "manage_users"
    MANAGE_ROLES = "manage_roles"
    MANAGE_PERMISSIONS = "manage_permissions"

    # Audit
    VIEW_AUDIT_LOGS = "view_audit_logs"


class TokenType(StrEnum):
    ACCESS = "access"
    REFRESH = "refresh"
    EMAIL_VERIFICATION = "email_verification"
    PASSWORD_RESET = "password_reset"


class AuditStatus(StrEnum):
    SUCCESS = "SUCCESS"
    DENIED = "DENIED"
    ERROR = "ERROR"


class AuditAccessType(StrEnum):
    NORMAL = "NORMAL"
    OVERRIDE = "OVERRIDE"
    ANONYMOUS = "ANONYMOUS"


# ── Role → Default Permission Codes mapping ───────────────────────────────────
ROLE_DEFAULT_PERMISSIONS: dict[RoleEnum, list[PermissionCode]] = {
    RoleEnum.PROFESSOR: [
        PermissionCode.VIEW_STUDENT_BASIC,
        PermissionCode.VIEW_OWN_SUBJECT,
        PermissionCode.VIEW_PASS_FAIL,
    ],
    RoleEnum.ASSISTANT_PROFESSOR: [
        PermissionCode.VIEW_STUDENT_BASIC,
        PermissionCode.VIEW_OWN_SUBJECT,
        PermissionCode.VIEW_PASS_FAIL,
    ],
    RoleEnum.PRINCIPAL: [
        PermissionCode.VIEW_STUDENT_BASIC,
        PermissionCode.VIEW_STUDENT_GENDER,
        PermissionCode.VIEW_STUDENT_COURSE,
        PermissionCode.VIEW_STUDENT_YEAR,
        PermissionCode.VIEW_ALL_SUBJECTS,
        PermissionCode.VIEW_MARKS,
        PermissionCode.VIEW_PASS_FAIL,
    ],
    RoleEnum.HOD: [
        PermissionCode.VIEW_STUDENT_BASIC,
        PermissionCode.VIEW_STUDENT_GENDER,
        PermissionCode.VIEW_STUDENT_COURSE,
        PermissionCode.VIEW_STUDENT_YEAR,
        PermissionCode.VIEW_ALL_SUBJECTS,
        PermissionCode.VIEW_MARKS,
        PermissionCode.VIEW_PASS_FAIL,
    ],
    RoleEnum.DEAN: [
        PermissionCode.VIEW_STUDENT_BASIC,
        PermissionCode.VIEW_STUDENT_GENDER,
        PermissionCode.VIEW_STUDENT_COURSE,
        PermissionCode.VIEW_STUDENT_YEAR,
        PermissionCode.VIEW_ALL_SUBJECTS,
        PermissionCode.VIEW_MARKS,
        PermissionCode.VIEW_PASS_FAIL,
    ],
    RoleEnum.CHAIRMAN: [
        PermissionCode.VIEW_STUDENT_BASIC,
        PermissionCode.VIEW_STUDENT_GENDER,
        PermissionCode.VIEW_STUDENT_COURSE,
        PermissionCode.VIEW_STUDENT_YEAR,
        PermissionCode.VIEW_ALL_SUBJECTS,
        PermissionCode.VIEW_MARKS,
        PermissionCode.VIEW_PASS_FAIL,
        PermissionCode.VIEW_FEE,
        PermissionCode.VIEW_DISCOUNT,
    ],
    RoleEnum.ADMIN: [
        PermissionCode.VIEW_STUDENT_BASIC,
        PermissionCode.VIEW_STUDENT_GENDER,
        PermissionCode.VIEW_STUDENT_BLOOD_GROUP,
        PermissionCode.VIEW_STUDENT_COURSE,
        PermissionCode.VIEW_STUDENT_YEAR,
        PermissionCode.VIEW_ALL_SUBJECTS,
        PermissionCode.VIEW_MARKS,
        PermissionCode.VIEW_PASS_FAIL,
        PermissionCode.VIEW_BANK_ACCOUNT,
        PermissionCode.VIEW_FEE,
        PermissionCode.VIEW_DISCOUNT,
        PermissionCode.CREATE_STUDENT,
        PermissionCode.UPDATE_STUDENT,
        PermissionCode.DELETE_STUDENT,
        PermissionCode.MANAGE_OVERRIDES,
        PermissionCode.MANAGE_USERS,
        PermissionCode.MANAGE_ROLES,
        PermissionCode.MANAGE_PERMISSIONS,
        PermissionCode.VIEW_AUDIT_LOGS,
    ],
}

# Roles that require subject-level authorization
SUBJECT_RESTRICTED_ROLES = {RoleEnum.PROFESSOR, RoleEnum.ASSISTANT_PROFESSOR}
