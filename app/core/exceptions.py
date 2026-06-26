"""
app/core/exceptions.py — Custom domain exceptions.

Every exception maps to a specific HTTP status and error code.
Error codes are documented in the OpenAPI spec.
"""
from fastapi import status


class AppException(Exception):
    """Base application exception."""

    status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR
    error_code: str = "INTERNAL_ERROR"
    message: str = "An unexpected error occurred."

    def __init__(self, detail: str | None = None) -> None:
        self.detail = detail or self.message
        super().__init__(self.detail)


# ── Authentication ─────────────────────────────────────────────────────────────

class TokenExpiredException(AppException):
    status_code = status.HTTP_401_UNAUTHORIZED
    error_code = "TOKEN_EXPIRED"
    message = "Your session has expired. Please log in again."


class TokenInvalidException(AppException):
    status_code = status.HTTP_401_UNAUTHORIZED
    error_code = "INVALID_TOKEN"
    message = "The provided token is invalid."


class TokenBlacklistedException(AppException):
    status_code = status.HTTP_401_UNAUTHORIZED
    error_code = "TOKEN_REVOKED"
    message = "This token has been revoked. Please log in again."


class InvalidCredentialsException(AppException):
    status_code = status.HTTP_401_UNAUTHORIZED
    error_code = "INVALID_CREDENTIALS"
    message = "Invalid email or password."


class AccountLockedException(AppException):
    status_code = status.HTTP_423_LOCKED
    error_code = "ACCOUNT_LOCKED"
    message = "Account temporarily locked due to repeated failed login attempts."


class EmailNotVerifiedException(AppException):
    status_code = status.HTTP_403_FORBIDDEN
    error_code = "EMAIL_NOT_VERIFIED"
    message = "Please verify your email address before logging in."


class AccountInactiveException(AppException):
    status_code = status.HTTP_403_FORBIDDEN
    error_code = "ACCOUNT_INACTIVE"
    message = "Account is inactive. Contact an administrator."


# ── Authorization ──────────────────────────────────────────────────────────────

class InsufficientRoleException(AppException):
    status_code = status.HTTP_403_FORBIDDEN
    error_code = "INSUFFICIENT_ROLE"
    message = "You do not have the required role to perform this action."


class SubjectAccessDeniedException(AppException):
    """Raised when a professor attempts to access a student from another department."""
    status_code = status.HTTP_403_FORBIDDEN
    error_code = "SUBJECT_ACCESS_DENIED"

    def __init__(self, student_id: str | None = None) -> None:
        if student_id:
            self.detail = (
                f"You are not authorized to view student id {student_id}. "
                "Contact admin to get access."
            )
        else:
            self.detail = (
                "You are not authorized to view this student. "
                "Contact admin to get access."
            )
        super(Exception, self).__init__(self.detail)


class InsufficientPermissionException(AppException):
    status_code = status.HTTP_403_FORBIDDEN
    error_code = "INSUFFICIENT_PERMISSION"
    message = "You do not have permission to perform this action."


# ── Resources ─────────────────────────────────────────────────────────────────

class UserNotFoundException(AppException):
    status_code = status.HTTP_404_NOT_FOUND
    error_code = "USER_NOT_FOUND"
    message = "User not found."


class StudentNotFoundException(AppException):
    status_code = status.HTTP_404_NOT_FOUND
    error_code = "STUDENT_NOT_FOUND"
    message = "Student not found."


class OverrideNotFoundException(AppException):
    status_code = status.HTTP_404_NOT_FOUND
    error_code = "OVERRIDE_NOT_FOUND"
    message = "Access override not found."


class RoleNotFoundException(AppException):
    status_code = status.HTTP_404_NOT_FOUND
    error_code = "ROLE_NOT_FOUND"
    message = "Role not found."


# ── Conflicts ─────────────────────────────────────────────────────────────────

class EmailAlreadyExistsException(AppException):
    status_code = status.HTTP_409_CONFLICT
    error_code = "EMAIL_ALREADY_EXISTS"
    message = "An account with this email address already exists."


class StudentCodeExistsException(AppException):
    status_code = status.HTTP_409_CONFLICT
    error_code = "STUDENT_CODE_EXISTS"
    message = "A student with this code already exists."


class OverrideAlreadyExistsException(AppException):
    status_code = status.HTTP_409_CONFLICT
    error_code = "OVERRIDE_ALREADY_EXISTS"
    message = "An access override already exists for this professor-student pair."


# ── Validation ────────────────────────────────────────────────────────────────

class PasswordPolicyException(AppException):
    status_code = status.HTTP_400_BAD_REQUEST
    error_code = "PASSWORD_POLICY_VIOLATION"

    def __init__(self, violations: list[str]) -> None:
        self.detail = "; ".join(violations)
        super(Exception, self).__init__(self.detail)


class PasswordMismatchException(AppException):
    status_code = status.HTTP_400_BAD_REQUEST
    error_code = "PASSWORD_MISMATCH"
    message = "Password and confirm password do not match."


class TokenUsedException(AppException):
    status_code = status.HTTP_400_BAD_REQUEST
    error_code = "TOKEN_ALREADY_USED"
    message = "This token has already been used."


class TokenExpiredLinkException(AppException):
    status_code = status.HTTP_400_BAD_REQUEST
    error_code = "TOKEN_LINK_EXPIRED"
    message = "This link has expired. Please request a new one."


# ── Infrastructure ────────────────────────────────────────────────────────────

class EncryptionException(AppException):
    status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    error_code = "ENCRYPTION_ERROR"
    message = "A cryptographic operation failed."
