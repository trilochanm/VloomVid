from datetime import datetime, timezone
import logging
import threading
from typing import Optional
from uuid import uuid4

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from backend.database.models import AdminAuditLogDB, UserDB
from backend.database.user_repository import UserRepository
from backend.services.admin_provisioning_service import ADMIN_LIFECYCLE_ADVISORY_LOCK_KEY

logger = logging.getLogger(__name__)

# Process-level mutex to serialize user lifecycle status mutations across concurrent threads
_USER_MUTATION_LOCK = threading.Lock()


class AdminUserServiceError(Exception):
    """Raised when an administrative user lifecycle mutation fails validation or business rules."""
    pass


class AdminUserService:
    """
    Manages administrator-controlled user lifecycle transitions (suspension, reactivation).
    Enforces atomic transactions, explicit audit logging, self-lockout prevention,
    last-admin/superadmin protection, and role-hierarchy safeguards.
    """

    def __init__(self, db: Session):
        self.db = db
        self.user_repo = UserRepository(db)

    def _acquire_transaction_lock(self) -> None:
        """
        Acquires an exclusive write lock appropriate to the underlying database engine
        to serialize user lifecycle mutations across concurrent transactions.

        CONCURRENCY & DEPLOYMENT MODEL:
        - PostgreSQL (Production Multi-Process):
          Uses transaction-scoped advisory locks via pg_advisory_xact_lock with the shared
          ADMIN_LIFECYCLE_ADVISORY_LOCK_KEY. This guarantees cross-process mutual exclusion
          across any number of backend workers and application instances throughout the
          entire transaction (pre-checks, mutations, and audit logging) until commit/rollback.

        - SQLite (Local Single-Process Development / Testing Only):
          Supported ONLY in single-process mode (single Uvicorn worker or CLI script).
          Multi-process concurrent writes on SQLite are NOT supported by the engine setup.
          Within the single process, _USER_MUTATION_LOCK (threading.Lock) ensures strict
          mutual exclusion across concurrent threads/requests. BEGIN IMMEDIATE is safely
          executed only when no transaction has started (e.g. in standalone script invocations);
          if SQLAlchemy has already initiated a transaction (e.g. during request dependency
          resolution), BEGIN IMMEDIATE is safely skipped to avoid driver errors, relying on
          the process mutex and SQLite transaction commit semantics.
        """
        try:
            bind = self.db.get_bind()
            dialect_name = bind.dialect.name if bind is not None else "sqlite"
        except Exception:
            dialect_name = "sqlite"

        if dialect_name == "sqlite":
            try:
                # SQLite: Only issue BEGIN IMMEDIATE if no transaction has been started yet
                if not self.db.in_transaction():
                    self.db.execute(text("BEGIN IMMEDIATE"))
            except Exception:
                # If transaction is already active, do not attempt nested transaction
                pass
        elif dialect_name == "postgresql":
            # PostgreSQL: Transaction-scoped advisory lock to serialize across connections and processes
            self.db.execute(text(f"SELECT pg_advisory_xact_lock({ADMIN_LIFECYCLE_ADVISORY_LOCK_KEY})"))

    def count_active_administrators(self) -> int:
        """Count the total number of active, non-suspended administrative accounts (admin + superadmin)."""
        statement = select(func.count(UserDB.id)).where(
            UserDB.role.in_(["admin", "superadmin"]),
            UserDB.is_active == True,
            UserDB.account_status == "active",
        )
        return self.db.scalar(statement) or 0

    def count_active_superadmins(self) -> int:
        """Count the total number of active, non-suspended superadministrator accounts."""
        statement = select(func.count(UserDB.id)).where(
            UserDB.role == "superadmin",
            UserDB.is_active == True,
            UserDB.account_status == "active",
        )
        return self.db.scalar(statement) or 0

    def suspend_user(
        self,
        target_user_id: str,
        operator: UserDB,
        reason: str,
    ) -> UserDB:
        """
        Suspend an account, immediately invalidating active sessions and preventing sign-in.
        Preserves credit balances, subscriptions, video jobs, and OAuth identities.

        Args:
            target_user_id: ID of the user account to suspend.
            operator: Authenticated administrator performing the action.
            reason: Mandatory explanation (5-500 characters).

        Returns:
            UserDB: The updated user record.

        Raises:
            AdminUserServiceError: If validation fails or safeguards are violated.
        """
        if not target_user_id or not target_user_id.strip():
            raise AdminUserServiceError("Target user ID is required.")

        if not reason or not reason.strip():
            raise AdminUserServiceError("A suspension reason is mandatory.")

        clean_reason = reason.strip()
        if len(clean_reason) < 5 or len(clean_reason) > 500:
            raise AdminUserServiceError("Suspension reason must be between 5 and 500 characters.")

        with _USER_MUTATION_LOCK:
            self._acquire_transaction_lock()

            target_user = self.user_repo.get_by_id(target_user_id.strip())
            if not target_user:
                raise AdminUserServiceError(f"User account '{target_user_id}' does not exist.")

            # Safeguard 1: Self-suspension is strictly prohibited
            if operator.id == target_user.id:
                raise AdminUserServiceError("Lockout safeguard: Self-suspension is strictly prohibited.")

            # Safeguard 2: Cannot suspend deleted accounts
            if target_user.account_status == "deleted":
                raise AdminUserServiceError("Cannot suspend an account that has been deleted and anonymized.")

            # Safeguard 2b: Cannot suspend deactivated accounts
            if target_user.account_status == "deactivated":
                raise AdminUserServiceError("Deactivated accounts cannot be suspended through this workflow.")

            # Safeguard 3: Already suspended check
            if target_user.account_status == "suspended":
                raise AdminUserServiceError("User account is already suspended.")

            # Safeguard 4: Role hierarchy
            # Standard admin may only suspend customer accounts
            if operator.role == "admin" and target_user.role in ("admin", "superadmin"):
                raise AdminUserServiceError(
                    "Standard administrators are restricted from suspending administrative accounts."
                )

            # Superadmin may manage customer and standard admin accounts (peer superadmin protected)
            if operator.role == "superadmin" and target_user.role == "superadmin":
                raise AdminUserServiceError(
                    "Superadministrators cannot suspend peer superadministrator accounts."
                )

            # Safeguard 5: Last active admin & superadmin protection
            if target_user.role in ("admin", "superadmin"):
                active_admins = self.count_active_administrators()
                if active_admins <= 1:
                    raise AdminUserServiceError(
                        "Lockout safeguard: Cannot suspend the last remaining active administrator."
                    )

            if target_user.role == "superadmin":
                active_superadmins = self.count_active_superadmins()
                if active_superadmins <= 1:
                    raise AdminUserServiceError(
                        "Lockout safeguard: Cannot suspend the last remaining active superadministrator."
                    )

            previous_status = target_user.account_status
            now = datetime.now(timezone.utc)

            try:
                # 1. Update user fields
                target_user.account_status = "suspended"
                target_user.is_active = False
                target_user.suspension_reason = clean_reason
                target_user.updated_at = now

                # 2. Record truthful audit log
                audit_log = AdminAuditLogDB(
                    id=str(uuid4()),
                    admin_user_id=operator.id,
                    target_user_id=target_user.id,
                    action="admin.suspend_user",
                    reason=clean_reason,
                    outcome="success",
                    details={
                        "target_email": target_user.email,
                        "previous_status": previous_status,
                        "new_status": "suspended",
                        "channel": "web",
                        "role": target_user.role,
                    },
                    created_at=now,
                )
                self.db.add(audit_log)

                # 3. Commit transaction atomically
                self.db.commit()
                self.db.refresh(target_user)

                logger.info(
                    "Administrator %s successfully suspended user %s (%s). Reason: %s",
                    operator.id,
                    target_user.id,
                    target_user.email,
                    clean_reason,
                )
                return target_user

            except Exception as e:
                self.db.rollback()
                logger.exception("Failed to suspend user %s", target_user_id)
                if isinstance(e, AdminUserServiceError):
                    raise
                raise AdminUserServiceError(f"Database error during user suspension: {e}") from e

    def reactivate_user(
        self,
        target_user_id: str,
        operator: UserDB,
        reason: Optional[str] = None,
    ) -> UserDB:
        """
        Reactivate a suspended account, restoring sign-in and platform access.

        Args:
            target_user_id: ID of the user account to reactivate.
            operator: Authenticated administrator performing the action.
            reason: Optional explanation (default assigned if omitted).

        Returns:
            UserDB: The updated user record.

        Raises:
            AdminUserServiceError: If validation fails or safeguards are violated.
        """
        if not target_user_id or not target_user_id.strip():
            raise AdminUserServiceError("Target user ID is required.")

        clean_reason = reason.strip() if reason and reason.strip() else "Administrative reactivation: account access restored."
        if len(clean_reason) > 500:
            raise AdminUserServiceError("Reactivation reason cannot exceed 500 characters.")

        with _USER_MUTATION_LOCK:
            self._acquire_transaction_lock()

            target_user = self.user_repo.get_by_id(target_user_id.strip())
            if not target_user:
                raise AdminUserServiceError(f"User account '{target_user_id}' does not exist.")

            # Safeguard 1: Cannot reactivate deleted accounts
            if target_user.account_status == "deleted":
                raise AdminUserServiceError("Cannot reactivate an account that has been deleted and anonymized.")

            # Safeguard 2: Cannot silently reactivate deactivated accounts
            if target_user.account_status == "deactivated":
                raise AdminUserServiceError(
                    "Deactivated accounts cannot be reactivated through this administrative workflow."
                )

            # Safeguard 3: Already active check
            if target_user.account_status == "active":
                raise AdminUserServiceError("User account is already active.")

            # Safeguard 4: Must be suspended
            if target_user.account_status != "suspended":
                raise AdminUserServiceError(
                    f"Account with status '{target_user.account_status}' cannot be reactivated through this workflow."
                )

            # Safeguard 5: Role hierarchy
            # Standard admin may only reactivate customer accounts
            if operator.role == "admin" and target_user.role in ("admin", "superadmin"):
                raise AdminUserServiceError(
                    "Standard administrators are restricted from managing administrative accounts."
                )

            # Superadmin may manage customer and standard admin accounts (peer superadmin protected)
            if operator.role == "superadmin" and target_user.role == "superadmin":
                raise AdminUserServiceError(
                    "Superadministrators cannot reactivate peer superadministrator accounts."
                )

            previous_status = target_user.account_status
            now = datetime.now(timezone.utc)

            try:
                # 1. Update user fields
                target_user.account_status = "active"
                target_user.is_active = True
                target_user.suspension_reason = None
                target_user.updated_at = now

                # 2. Record truthful audit log
                audit_log = AdminAuditLogDB(
                    id=str(uuid4()),
                    admin_user_id=operator.id,
                    target_user_id=target_user.id,
                    action="admin.reactivate_user",
                    reason=clean_reason,
                    outcome="success",
                    details={
                        "target_email": target_user.email,
                        "previous_status": previous_status,
                        "new_status": "active",
                        "channel": "web",
                        "role": target_user.role,
                    },
                    created_at=now,
                )
                self.db.add(audit_log)

                # 3. Commit transaction atomically
                self.db.commit()
                self.db.refresh(target_user)

                logger.info(
                    "Administrator %s successfully reactivated user %s (%s).",
                    operator.id,
                    target_user.id,
                    target_user.email,
                )
                return target_user

            except Exception as e:
                self.db.rollback()
                logger.exception("Failed to reactivate user %s", target_user_id)
                if isinstance(e, AdminUserServiceError):
                    raise
                raise AdminUserServiceError(f"Database error during user reactivation: {e}") from e
