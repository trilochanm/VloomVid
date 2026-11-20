import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr
from typing import Protocol

from backend.config import settings


class EmailDeliveryError(Exception):
    """Raised when an email cannot be delivered."""


class PasswordResetEmailSender(Protocol):
    def send_password_reset(
        self,
        *,
        recipient: str,
        reset_url: str,
        expires_in_minutes: int,
    ) -> None: ...


class GmailSMTPAdapter:
    def send_password_reset(
        self,
        *,
        recipient: str,
        reset_url: str,
        expires_in_minutes: int,
    ) -> None:
        if settings.MAIL_PROVIDER.lower() != "gmail":
            raise EmailDeliveryError("Unsupported mail provider.")
        if not settings.MAIL_USE_TLS:
            raise EmailDeliveryError("SMTP STARTTLS is required.")
        if not all(
            (
                settings.MAIL_HOST,
                settings.MAIL_PORT,
                settings.MAIL_USERNAME,
                settings.MAIL_PASSWORD,
                settings.MAIL_FROM_EMAIL,
            )
        ):
            raise EmailDeliveryError("Gmail SMTP is not fully configured.")

        message = EmailMessage()
        message["Subject"] = "PRISMXP AI Admin Password Reset"
        message["From"] = formataddr(
            (settings.MAIL_FROM_NAME, settings.MAIL_FROM_EMAIL)
        )
        message["To"] = recipient
        message.set_content(
            "A password reset was requested for your PRISMXP AI administrator "
            "account.\n\n"
            f"Use this link to choose a new password: {reset_url}\n\n"
            f"This link expires in {expires_in_minutes} minutes and can be used "
            "only once. If you did not request this change, you can ignore this "
            "message."
        )

        try:
            with smtplib.SMTP(
                settings.MAIL_HOST,
                settings.MAIL_PORT,
                timeout=10,
            ) as smtp:
                smtp.ehlo()
                smtp.starttls(context=ssl.create_default_context())
                smtp.ehlo()
                smtp.login(settings.MAIL_USERNAME, settings.MAIL_PASSWORD)
                smtp.send_message(message)
        except (OSError, smtplib.SMTPException) as error:
            raise EmailDeliveryError(
                f"Gmail SMTP delivery failed ({type(error).__name__})."
            ) from error
