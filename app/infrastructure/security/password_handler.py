"""
app/infrastructure/security/password_handler.py — Argon2id password hashing.

Security properties:
  - Argon2id (hybrid of Argon2i and Argon2d): resistant to side-channel
    AND GPU-based attacks.
  - Pepper: secret appended to password before hashing; stored in env,
    not in DB. Even a full DB leak cannot be cracked without the pepper.
  - asyncio.to_thread: offloads CPU-bound hashing from the async event loop.
  - check_needs_rehash: automatically upgrades hashes if parameters change.
"""
import asyncio

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, VerificationError, InvalidHashError

from app.config import settings
from app.core.exceptions import InvalidCredentialsException


class PasswordHandler:
    """Argon2id password hashing with pepper and async-safe execution."""

    def __init__(self) -> None:
        self._hasher = PasswordHasher(
            time_cost=settings.ARGON2_TIME_COST,
            memory_cost=settings.ARGON2_MEMORY_COST,
            parallelism=settings.ARGON2_PARALLELISM,
        )

    def _peppered(self, password: str) -> str:
        """Append pepper to password before hashing/verifying."""
        return f"{password}{settings.PASSWORD_PEPPER}"

    async def hash_password(self, password: str) -> str:
        """
        Hash a password using Argon2id + pepper.
        Runs in a thread pool to avoid blocking the event loop.
        """
        peppered = self._peppered(password)
        return await asyncio.to_thread(self._hasher.hash, peppered)

    async def verify_password(self, hashed: str, plain: str) -> bool:
        """
        Verify a password against its Argon2id hash.
        Returns True if valid. Raises InvalidCredentialsException on mismatch.
        """
        peppered = self._peppered(plain)
        try:
            await asyncio.to_thread(self._hasher.verify, hashed, peppered)
            return True
        except VerifyMismatchError:
            raise InvalidCredentialsException()
        except (VerificationError, InvalidHashError) as exc:
            raise InvalidCredentialsException() from exc

    def needs_rehash(self, hashed: str) -> bool:
        """
        Returns True if the hash was created with outdated parameters.
        Call this during login — re-hash if needed while plaintext is available.
        """
        return self._hasher.check_needs_rehash(hashed)

    @staticmethod
    def validate_password_policy(password: str) -> list[str]:
        """
        Validates password against security policy.
        Returns list of violation messages (empty = valid).
        """
        errors = []
        if len(password) < settings.PASSWORD_MIN_LENGTH:
            errors.append(
                f"Password must be at least {settings.PASSWORD_MIN_LENGTH} characters."
            )
        if not any(c.isupper() for c in password):
            errors.append("Password must contain at least one uppercase letter.")
        if not any(c.islower() for c in password):
            errors.append("Password must contain at least one lowercase letter.")
        if not any(c.isdigit() for c in password):
            errors.append("Password must contain at least one digit.")
        if not any(c in "!@#$%^&*()_+-=[]{}|;':\",./<>?" for c in password):
            errors.append("Password must contain at least one special character.")
        return errors


# Singleton instance
password_handler = PasswordHandler()
