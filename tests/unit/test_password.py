"""
tests/unit/test_password.py — Password handler unit tests.
"""
import pytest

from app.infrastructure.security.password_handler import PasswordHandler


@pytest.fixture
def handler():
    return PasswordHandler()


@pytest.mark.asyncio
class TestPasswordHandler:
    async def test_hash_and_verify(self, handler):
        """Hashed password must verify successfully."""
        hashed = await handler.hash_password("SecurePassword123!")
        result = await handler.verify_password(hashed, "SecurePassword123!")
        assert result is True

    async def test_wrong_password_raises(self, handler):
        """Wrong password must raise InvalidCredentialsException."""
        from app.core.exceptions import InvalidCredentialsException
        hashed = await handler.hash_password("CorrectPassword123!")
        with pytest.raises(InvalidCredentialsException):
            await handler.verify_password(hashed, "WrongPassword123!")

    async def test_hashes_are_unique(self, handler):
        """Same password must produce different hashes (Argon2 salting)."""
        hash1 = await handler.hash_password("SamePassword123!")
        hash2 = await handler.hash_password("SamePassword123!")
        assert hash1 != hash2

    async def test_plaintext_not_in_hash(self, handler):
        """Plaintext password must never appear in the stored hash."""
        password = "SecurePassword123!"
        hashed = await handler.hash_password(password)
        assert password not in hashed


class TestPasswordPolicy:
    def test_valid_password(self):
        violations = PasswordHandler.validate_password_policy("Secure@Pass1234")
        assert len(violations) == 0

    def test_too_short(self):
        violations = PasswordHandler.validate_password_policy("Short1!")
        assert any("characters" in v for v in violations)

    def test_no_uppercase(self):
        violations = PasswordHandler.validate_password_policy("nouppercase123!")
        assert any("uppercase" in v for v in violations)

    def test_no_digit(self):
        violations = PasswordHandler.validate_password_policy("NoDigitHere!!")
        assert any("digit" in v for v in violations)

    def test_no_special_char(self):
        violations = PasswordHandler.validate_password_policy("NoSpecialChar123")
        assert any("special" in v for v in violations)

    def test_no_lowercase(self):
        violations = PasswordHandler.validate_password_policy("NOLOWERCASE123!")
        assert any("lowercase" in v for v in violations)
