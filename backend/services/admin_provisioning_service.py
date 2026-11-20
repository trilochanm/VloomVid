from datetime import datetime, timezone
import logging
import threading
from typing import Optional
from uuid import uuid4

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from backend.auth.password import hash_password
from backend.database.models import AdminAuditLogDB, UserDB
from backend.database.user_repository import UserRepository

logger = logging.getLogger(__name__)

ALLOWED_ADMIN_ROLES = {"admin", "superadmin"}

# Shared PostgreSQL transaction-scoped advisory lock key for all administrative role and lifecycle mutations
ADMIN_LIFECYCLE_ADVISORY_LOCK_KEY: int = 719283921

# Process-level mutex to serialize administrative role mutations across concurrent threads
_ROLE_MUTATION_LOCK = threading.Lock()


class AdminProvisioningError(Exception):
    """Raised when an administrative provisioning or role mutation fails validation."""
    pass


class AdminProvisioningService:
    """
    Manages safe, explicit role assignment and administrator provisioning.
    Enforces atomic transactions, explicit confirmation, lockout protection,
    and truth-in-auditing without fabricating administrator identities.
    """

    def __init__(self, db: Session):
        self.db = db
        self.user_repo = UserRepository(db)

    def _acquire_transaction_lock(self) -> None:
        """
        Acquires an exclusive write lock appropriate to the underlying database engine
        to serialize administrative role mutations across concurrent transactions.
        """
        try:
            bind = self.db.get_bind()
            dialect_name = bind.dialect.name if bind is not None else "sqlite"
        except Exception:
            dialect_name = "sqlite"

        if dialect_name == "sqlite":
            try:
                self.db.execute(text("BEGIN IMMEDIATE"))
            except Exception:
                # If transaction is already in immediate mode or active, continue safely
                pass
        elif dialect_name == "postgresql":
            # PostgreSQL transaction-scoped advisory lock to serialize across connections
            self.db.execute(text(f"SELECT pg_advisory_xact_lock({ADMIN_LIFECYCLE_ADVISORY_LOCK_KEY})"))

    def count_active_administrators(self) -> int:
        """
        Count the total number of active, non-suspended administrative accounts.
        """
        statement = select(func.count(UserDB.id)).where(
            UserDB.role.in_(list(ALLOWED_ADMIN_ROLES)),
            UserDB.is_active == True,
            UserDB.account_status == "active",
        )
        return self.db.scalar(statement) or 0

    def promote_to_admin(
        self,
        email: str,
        role: str = "admin",
        operator_id: Optional[str] = None,
        confirm: bool = False,
    ) -> UserDB:
        """
        Promote an existing account to an administrative role ('admin' or 'superadmin').

        Args:
            email: Exact email address of the existing user.
            role: Target role ('admin' or 'superadmin').
            operator_id: ID of the administrator issuing the command, or None for CLI.
            confirm: Mandatory explicit confirmation flag.

        Returns:
            UserDB: The updated user record.

        Raises:
            AdminProvisioningError: If validation fails, confirmation is missing,
                                   or the target user is ineligible.
        """
        if not email or not email.strip():
            raise AdminProvisioningError("Email address is required.")

        clean_email = email.strip().lower()

        if role not in ALLOWED_ADMIN_ROLES:
            raise AdminProvisioningError(
                f"Invalid administrative role '{role}'. Allowed roles: {', '.join(sorted(ALLOWED_ADMIN_ROLES))}."
            )

        if not confirm:
            raise AdminProvisioningError(
                "Explicit confirmation (confirm=True) is required to execute an administrator role change."
            )

        with _ROLE_MUTATION_LOCK:
            self._acquire_transaction_lock()

            user = self.user_repo.get_by_email(clean_email)
            if not user:
                raise AdminProvisioningError(f"User with email '{clean_email}' does not exist.")

            if not user.is_active or user.account_status != "active":
                raise AdminProvisioningError(
                    f"Cannot promote user: account is not active (is_active={user.is_active}, status='{user.account_status}')."
                )

            if user.role == role:
                raise AdminProvisioningError(f"User '{clean_email}' already has the '{role}' role.")

            previous_role = user.role
            now = datetime.now(timezone.utc)

            try:
                # 1. Update user role
                user.role = role
                user.updated_at = now

                # 2. Record truthful audit log
                # If no operator is present (CLI bootstrap), truthfully designate the system CLI channel
                actor_id = operator_id if operator_id else "system:cli_provisioning"
                audit_log = AdminAuditLogDB(
                    id=str(uuid4()),
                    admin_user_id=actor_id,
                    target_user_id=user.id,
                    action="admin.provision_role",
                    reason=f"Role promoted from '{previous_role}' to '{role}'.",
                    outcome="success",
                    details={
                        "target_email": user.email,
                        "previous_role": previous_role,
                        "new_role": role,
                        "channel": "cli" if not operator_id else "web",
                    },
                    created_at=now,
                )
                self.db.add(audit_log)

                # 3. Commit transaction atomically
                self.db.commit()
                self.db.refresh(user)

                logger.info(
                    "Successfully promoted user %s (%s) from '%s' to '%s' by %s",
                    user.id,
                    clean_email,
                    previous_role,
                    role,
                    actor_id,
                )
                return user

            except Exception as e:
                self.db.rollback()
                logger.exception("Failed to execute administrator promotion for %s", clean_email)
                if isinstance(e, AdminProvisioningError):
                    raise
                raise AdminProvisioningError(f"Database error during admin promotion: {e}") from e

    def demote_to_customer(
        self,
        email: str,
        operator_id: Optional[str] = None,
        confirm: bool = False,
    ) -> UserDB:
        """
        Demote an administrator account back to a customer role with lockout safeguards.

        Args:
            email: Exact email address of the user to demote.
            operator_id: ID of the administrator issuing the command, or None for CLI.
            confirm: Mandatory explicit confirmation flag.

        Returns:
            UserDB: The updated user record.

        Raises:
            AdminProvisioningError: If demotion would cause administrator lockout,
                                   self-demotion, or validation failure.
        """
        if not email or not email.strip():
            raise AdminProvisioningError("Email address is required.")

        clean_email = email.strip().lower()

        if not confirm:
            raise AdminProvisioningError(
                "Explicit confirmation (confirm=True) is required to demote an administrator."
            )

        with _ROLE_MUTATION_LOCK:
            self._acquire_transaction_lock()

            user = self.user_repo.get_by_email(clean_email)
            if not user:
                raise AdminProvisioningError(f"User with email '{clean_email}' does not exist.")

            if user.role == "customer":
                raise AdminProvisioningError(f"User '{clean_email}' is already a customer.")

            # Lockout safeguard 1: Self-demotion prevention
            if operator_id and operator_id == user.id:
                raise AdminProvisioningError("Lockout safeguard: Self-demotion is strictly prohibited.")

            # Lockout safeguard 2: Last-active-admin protection (evaluated inside the exclusive lock)
            active_admins = self.count_active_administrators()
            if active_admins <= 1:
                raise AdminProvisioningError(
                    "Lockout safeguard: Cannot demote the last remaining active administrator."
                )

            previous_role = user.role
            now = datetime.now(timezone.utc)

            try:
                user.role = "customer"
                user.updated_at = now

                actor_id = operator_id if operator_id else "system:cli_provisioning"
                audit_log = AdminAuditLogDB(
                    id=str(uuid4()),
                    admin_user_id=actor_id,
                    target_user_id=user.id,
                    action="admin.demote_role",
                    reason=f"Role demoted from '{previous_role}' to 'customer'.",
                    outcome="success",
                    details={
                        "target_email": user.email,
                        "previous_role": previous_role,
                        "new_role": "customer",
                        "channel": "cli" if not operator_id else "web",
                    },
                    created_at=now,
                )
                self.db.add(audit_log)

                self.db.commit()
                self.db.refresh(user)

                logger.info(
                    "Successfully demoted user %s (%s) from '%s' to 'customer' by %s",
                    user.id,
                    clean_email,
                    previous_role,
                    actor_id,
                )
                return user

            except Exception as e:
                self.db.rollback()
                logger.exception("Failed to execute administrator demotion for %s", clean_email)
                if isinstance(e, AdminProvisioningError):
                    raise
                raise AdminProvisioningError(f"Database error during admin demotion: {e}") from e

    def set_initial_password(
        self,
        email: str,
        password: str,
        operator_id: Optional[str] = None,
        confirm: bool = False,
    ) -> UserDB:
        """
        Establish an initial password for an existing OAuth-only account that currently has no password.
        Rejects accounts that already have a password set, are inactive/suspended, or fail validation.
        Preserves linked OAuth identities and current account role.

        Args:
            email: Exact email address of the existing user.
            password: The plain-text password to hash and set (never logged or stored).
            operator_id: ID of the administrator issuing the command, or None for CLI.
            confirm: Mandatory explicit confirmation flag.

        Returns:
            UserDB: The updated user record.

        Raises:
            AdminProvisioningError: If validation fails, confirmation is missing,
                                   the account already has a password, or account is ineligible.
        """
        if not email or not email.strip():
            raise AdminProvisioningError("Email address is required.")

        clean_email = email.strip().lower()

        if not confirm:
            raise AdminProvisioningError(
                "Explicit confirmation (confirm=True) is required to set an initial password."
            )

        if not password or len(password) < 8:
            raise AdminProvisioningError("Password must be at least 8 characters long.")

        if len(password) > 128:
            raise AdminProvisioningError("Password cannot exceed 128 characters.")

        with _ROLE_MUTATION_LOCK:
            self._acquire_transaction_lock()

            user = self.user_repo.get_by_email(clean_email)
            if not user:
                raise AdminProvisioningError(f"User with email '{clean_email}' does not exist.")

            if not user.is_active or user.account_status != "active":
                raise AdminProvisioningError(
                    f"Cannot set password: account is not active (is_active={user.is_active}, status='{user.account_status}')."
                )

            # Security safeguard: only permit setting an initial password if password_hash is currently NULL or empty
            if user.password_hash:
                raise AdminProvisioningError(
                    f"Account '{clean_email}' already has a password configured. "
                    "Setting an initial password is only permitted on OAuth-only accounts without an existing password."
                )

            now = datetime.now(timezone.utc)

            try:
                # 1. Securely hash password with Argon2
                user.password_hash = hash_password(password)
                user.updated_at = now

                # 2. Record truthful audit log
                actor_id = operator_id if operator_id else "system:cli_provisioning"
                audit_log = AdminAuditLogDB(
                    id=str(uuid4()),
                    admin_user_id=actor_id,
                    target_user_id=user.id,
                    action="admin.set_password",
                    reason="Initial password credential established for OAuth-only account.",
                    outcome="success",
                    details={
                        "target_email": user.email,
                        "action": "initial_password_setup",
                        "channel": "cli" if not operator_id else "web",
                        "has_password": True,
                    },
                    created_at=now,
                )
                self.db.add(audit_log)

                # 3. Commit transaction atomically
                self.db.commit()
                self.db.refresh(user)

                logger.info(
                    "Successfully established initial password for user %s (%s) by %s",
                    user.id,
                    clean_email,
                    actor_id,
                )
                return user

            except Exception as e:
                self.db.rollback()
                logger.exception("Failed to set initial password for %s", clean_email)
                if isinstance(e, AdminProvisioningError):
                    raise
                raise AdminProvisioningError(f"Database error during password setup: {e}") from e
