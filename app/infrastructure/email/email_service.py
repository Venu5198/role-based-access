"""
app/infrastructure/email/email_service.py — Email dispatch service.

Supports two backends:
  - console: Prints email to stdout (development / testing)
  - smtp: Sends real email via SMTP (production)

Password reset and email verification tokens are generated as URL-safe
random tokens and stored as SHA-256 hashes in the database.
"""
import hashlib
import secrets
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

import structlog

from app.config import settings

logger = structlog.get_logger(__name__)


class EmailService:
    """Handles email dispatch for verification and password reset flows."""

    def _generate_token(self) -> tuple[str, str]:
        """
        Generates a secure random token and its SHA-256 hash.
        Returns: (plain_token, sha256_hash)
        """
        plain = secrets.token_urlsafe(32)
        hashed = hashlib.sha256(plain.encode()).hexdigest()
        return plain, hashed

    async def send_verification_email(self, to_email: str, name: str) -> tuple[str, str]:
        """
        Sends an email verification link.
        Returns: (plain_token, sha256_hash) — store hash in DB, send plain in email.
        """
        plain, hashed = self._generate_token()
        subject = "Verify your email address — Student Management System"
        body = f"""
Hi {name},

Please verify your email address by clicking the link below:

  http://localhost:8000/v1/verify-email?token={plain}

This link expires in 24 hours.

If you did not register, please ignore this email.

— Student Management System
"""
        await self._send(to_email, subject, body)
        return plain, hashed

    async def send_password_reset_email(self, to_email: str, name: str) -> tuple[str, str]:
        """
        Sends a password reset link.
        Returns: (plain_token, sha256_hash)
        """
        plain, hashed = self._generate_token()
        subject = "Reset your password — Student Management System"
        body = f"""
Hi {name},

We received a request to reset your password. Click the link below:

  http://localhost:8000/v1/reset-password?token={plain}

This link expires in 1 hour.

If you did not request this, please ignore this email.

— Student Management System
"""
        await self._send(to_email, subject, body)
        return plain, hashed

    async def _send(self, to_email: str, subject: str, body: str) -> None:
        """Dispatch email via configured backend."""
        if settings.EMAIL_BACKEND == "console":
            logger.info(
                "email.console",
                to=to_email,
                subject=subject,
                body=body,
            )
            return

        # SMTP backend
        msg = MIMEMultipart()
        msg["From"] = settings.EMAIL_FROM
        msg["To"] = to_email
        msg["Subject"] = subject
        msg.attach(MIMEText(body, "plain"))

        try:
            with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT) as server:
                server.starttls()
                if settings.SMTP_USER:
                    server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
                server.send_message(msg)
            logger.info("email.sent", to=to_email, subject=subject)
        except Exception as exc:
            logger.error("email.failed", to=to_email, error=str(exc))
            # Do not re-raise — email failure should not break the user flow


# Singleton instance
email_service = EmailService()
