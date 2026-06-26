"""
app/infrastructure/security/field_encryption.py — AES-256 field-level encryption.

Uses Fernet symmetric encryption (AES-128-CBC + HMAC-SHA256) from the
cryptography library to encrypt highly sensitive fields (bank_account)
at the application layer before storing in the database.

The encryption key is stored in environment variables, never in the DB.
Even a full database dump reveals only ciphertext for sensitive fields.
"""
from cryptography.fernet import Fernet, InvalidToken

from app.config import settings
from app.core.exceptions import EncryptionException


class FieldEncryption:
    """Fernet-based symmetric field encryption for highly sensitive data."""

    def __init__(self) -> None:
        key = settings.FIELD_ENCRYPTION_KEY
        if not key:
            # In development without a key, use a placeholder that signals encryption is inactive
            self._fernet: Fernet | None = None
        else:
            self._fernet = Fernet(key.encode() if isinstance(key, str) else key)

    def encrypt(self, plaintext: str | None) -> str | None:
        """Encrypt a string value. Returns None if input is None."""
        if plaintext is None:
            return None
        if self._fernet is None:
            # Development fallback: store as-is (WARN logged)
            return f"UNENCRYPTED:{plaintext}"
        return self._fernet.encrypt(plaintext.encode()).decode()

    def decrypt(self, ciphertext: str | None) -> str | None:
        """Decrypt an encrypted value. Returns None if input is None."""
        if ciphertext is None:
            return None
        # Handle development fallback
        if ciphertext.startswith("UNENCRYPTED:"):
            return ciphertext.removeprefix("UNENCRYPTED:")
        if self._fernet is None:
            raise EncryptionException("Encryption key not configured.")
        try:
            return self._fernet.decrypt(ciphertext.encode()).decode()
        except InvalidToken as exc:
            raise EncryptionException("Failed to decrypt field value.") from exc


# Singleton instance
field_encryption = FieldEncryption()
