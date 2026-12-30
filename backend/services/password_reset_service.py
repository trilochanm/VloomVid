import hashlib
import hmac
import logging
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

from sqlalchemy.orm import Session

from backend.auth.password import hash_password
from backend.config import settings
from backend.database.models import UserDB
from backend.database.password_reset_repository import PasswordResetRepository
from backend.services.email_delivery import (
    EmailDeliveryError,
    GmailSMTPAdapter,
    PasswordResetEmailSender,
)


logger = logging.getLogger(__name__)

GENERIC_REQUEST_MESSAGE = (
    "If an eligible account exists, password reset instructions will be sent."
)
INVALID_TOKEN_MESSAGE = "This reset link is invalid, expired, or already used."


class PasswordResetRateLimitExceeded(Exception):
    """Raised when a password-reset request exceeds its configured limits."""


class PasswordResetService:
    def __init__(
        self,
        db: Session,
        email_sender: PasswordResetEmailSender | None = None,
    ):
        self.db = db
        self.repository = PasswordResetRepository(db)
        self.email_sender = email_sender or GmailSMTPAdapter()

    @staticmethod
    def _eligible_admin(user: UserDB | None) -> bool:
        return (
            user is not None
            and user.role in ("admin", "superadmin")
            and user.is_active
            and user.account_status == "active"
        )

    @staticmethod
    def _eligible_customer(user: UserDB | None) -> bool:
        return (
            user is not None
            and user.role == "customer"
            and user.is_active
            and user.account_status == "active"
        )

    def _is_eligible(self, user: UserDB | None, *, audience: str) -> bool:
        if audience == "customer":
            return self._eligible_customer(user)
        return self._eligible_admin(user)

    @staticmethod
    def _rate_limit_hash(scope: str, identity: str) -> str:
        if not settings.JWT_SECRET_KEY:
            raise RuntimeError(
                "JWT_SECRET_KEY is required for password-reset rate limiting."
            )
        key = f"{scope}:{identity}".encode("utf-8")
        return hmac.new(
            settings.JWT_SECRET_KEY.encode("utf-8"),
            key,
            hashlib.sha256,
        ).hexdigest()

    def _check_rate_limits(
        self,
        *,
        scope: str,
        ip_address: str,
        identity: str,
    ) -> None:
        now = datetime.now(timezone.utc)
        if scope == "request":
            limits = [
                (
                    self._rate_limit_hash("request-ip", ip_address),
                    15 * 60,
                    10,
                ),
                (
                    self._rate_limit_hash("request-email", identity),
                    60 * 60,
                    3,
                ),
            ]
        else:
            limits = [
                (
                    self._rate_limit_hash("confirm-ip", ip_address),
                    15 * 60,
                    10,
                ),
                (
                    self._rate_limit_hash("confirm-token", identity),
                    15 * 60,
                    5,
                ),
            ]

        if not self.repository.consume_rate_limits(limits=limits, now=now):
            raise PasswordResetRateLimitExceeded

    def request_password_reset(
        self,
        *,
        email: str,
        ip_address: str,
    ) -> tuple[str, str, int] | None:
        normalized_email = email.strip().lower()
        self.check_request_rate_limit(
            email=normalized_email,
            ip_address=ip_address,
        )
        return self._create_reset_delivery(normalized_email)

    def check_request_rate_limit(
        self,
        *,
        email: str,
        ip_address: str,
    ) -> None:
        normalized_email = email.strip().lower()
        self._check_rate_limits(
            scope="request",
            ip_address=ip_address,
            identity=normalized_email,
        )

    def process_password_reset_request(
        self,
        *,
        email: str,
        audience: str = "admin",
    ) -> None:
        delivery = self._create_reset_delivery(
            email.strip().lower(),
            audience=audience,
        )
        self.deliver_reset_email(delivery)

    def _create_reset_delivery(
        self,
        normalized_email: str,
        *,
        audience: str = "admin",
    ) -> tuple[str, str, int] | None:
        user = self.repository.get_user_by_email(normalized_email)
        if not self._is_eligible(user, audience=audience):
            return None

        raw_token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
        now = datetime.now(timezone.utc)
        expires_at = now + timedelta(
            minutes=settings.PASSWORD_RESET_TOKEN_EXPIRE_MINUTES
        )

        self.repository.create_token(
            user_id=user.id,
            token_hash=token_hash,
            created_at=now,
            expires_at=expires_at,
        )
        self.db.commit()

        reset_path = (
            "/reset-password"
            if audience == "customer"
            else "/admin/reset-password"
        )
        reset_url = (
            f"{settings.PASSWORD_RESET_BASE_URL.rstrip('/')}"
            f"{reset_path}#token={quote(raw_token, safe='')}"
        )
        return (
            user.email,
            reset_url,
            settings.PASSWORD_RESET_TOKEN_EXPIRE_MINUTES,
        )

    def deliver_reset_email(
        self,
        delivery: tuple[str, str, int] | None,
    ) -> None:
        if delivery is None:
            return

        recipient, reset_url, expires_in_minutes = delivery
        try:
            self.email_sender.send_password_reset(
                recipient=recipient,
                reset_url=reset_url,
                expires_in_minutes=expires_in_minutes,
            )
        except EmailDeliveryError as error:
            logger.warning(
                "Password reset email delivery failed; error_type=%s",
                type(error).__name__,
            )

    def confirm_password_reset(
        self,
        *,
        raw_token: str,
        new_password: str,
        ip_address: str,
        audience: str = "admin",
    ) -> bool:
        token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
        self._check_rate_limits(
            scope="confirm",
            ip_address=ip_address,
            identity=token_hash,
        )

        now = datetime.now(timezone.utc)
        try:
            consumed = self.repository.consume_token(
                token_hash=token_hash,
                now=now,
            )
            if consumed is None:
                self.db.rollback()
                return False

            token, user = consumed
            if not self._is_eligible(user, audience=audience):
                self.db.commit()
                return False

            user.password_hash = hash_password(new_password)
            user.auth_token_version += 1
            self.repository.revoke_other_tokens(
                user_id=user.id,
                consumed_token_id=token.id,
                revoked_at=now,
            )
            self.db.commit()
            return True
        except Exception:
            self.db.rollback()
            raise
