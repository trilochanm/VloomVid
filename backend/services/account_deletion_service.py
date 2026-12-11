from datetime import datetime, timezone
import logging
from pathlib import Path
from typing import Optional

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from backend.auth.password import verify_password
from backend.config import settings
from backend.database.models import (
    CreditLedgerEntryDB,
    UserCreditAccountDB,
    UserDB,
    UserOAuthAccountDB,
    UserSubscriptionDB,
    VideoJobDB,
)
from backend.services.credit_service import CreditService
from backend.services.welcome_bonus_tombstone import (
    record_welcome_bonus_tombstones,
)

logger = logging.getLogger(__name__)


class ActiveGenerationsProcessingError(Exception):
    """Raised when an account cannot be deleted because video generations are actively processing."""
    def __init__(self, message: str, active_jobs: Optional[list[dict]] = None):
        super().__init__(message)
        self.active_jobs = active_jobs or []


class InvalidDeletionCredentialsError(Exception):
    """Raised when verification credentials (password or confirmation phrase) are invalid."""
    pass


def _safe_delete_file(file_path: Optional[str]) -> None:
    """
    Safely delete a stored video output or uploaded image path.
    Prevents path traversal and ensures files can only be unlinked
    if they reside within the configured application output directory.
    """
    if not file_path:
        return

    output_root = Path(settings.OUTPUT_DIR).resolve()
    candidate = Path(file_path)

    if candidate.is_absolute():
        resolved = candidate.resolve(strict=False)
    else:
        configured_parts = tuple(
            p for p in Path(settings.OUTPUT_DIR).parts if p not in (".", "")
        )
        if configured_parts and candidate.parts[: len(configured_parts)] == configured_parts:
            candidate = Path(*candidate.parts[len(configured_parts) :])
        elif candidate.parts and candidate.parts[0] == output_root.name:
            candidate = Path(*candidate.parts[1:])
        resolved = (output_root / candidate).resolve(strict=False)

    try:
        resolved.relative_to(output_root)
    except ValueError:
        logger.error("Refusing to delete file outside application output root: %s", resolved)
        return

    try:
        if resolved.is_file():
            resolved.unlink(missing_ok=True)
            logger.info("Successfully deleted user media file: %s", resolved)
    except OSError:
        logger.exception("Failed to delete user media file: %s", resolved)


class AccountDeletionService:
    """
    Orchestrates secure customer-initiated account deletion and data retention.
    
    Compliance & Retention rules:
    - Retains immutable financial audit records (CreditLedgerEntryDB, subscription billing history).
    - Safely removes customer media assets (uploaded images and generated video outputs) with traversal protection.
    - Cancels any active subscriptions and queued generation jobs.
    - Rejects deletion if video jobs are actively processing to prevent cost/ledger race conditions.
    - Unlinks external OAuth accounts.
    - Anonymizes customer PII (email, password hash) and deactivates the user record (is_active = False),
      instantly revoking existing access tokens.
    """

    def __init__(self, db: Session):
        self.db = db
        self.credit_service = CreditService(db)

    def _safe_refund_job(self, job_id: str, context_label: str) -> None:
        """Attempt a job refund inside a savepoint so a DB error cannot abort
        the outer account-deletion transaction on PostgreSQL."""
        try:
            with self.db.begin_nested():
                self.credit_service.refund_failed_generation(job_id=job_id)
        except Exception:
            logger.exception(
                "Error refunding %s job %s during account deletion",
                context_label,
                job_id,
            )

    def delete_account(
        self,
        user: UserDB,
        password: Optional[str] = None,
        confirmation_phrase: Optional[str] = None,
    ) -> None:
        """
        Execute safe deletion and data retention workflow for the specified user.
        """
        # 1. Verification of identity / intent
        if user.password_hash:
            if not password:
                raise InvalidDeletionCredentialsError(
                    "Current password is required to delete your account."
                )
            if not verify_password(password, user.password_hash):
                raise InvalidDeletionCredentialsError(
                    "Current password is incorrect."
                )
        else:
            # OAuth-only account without password
            expected_phrase = "DELETE MY ACCOUNT"
            if not confirmation_phrase or confirmation_phrase.strip().upper() != expected_phrase:
                raise InvalidDeletionCredentialsError(
                    "Please type 'DELETE MY ACCOUNT' to confirm account deletion."
                )

        now = datetime.now(timezone.utc)

        # 2. Check and handle in-progress processing jobs safely
        processing_statement = select(VideoJobDB).where(
            VideoJobDB.user_id == user.id,
            VideoJobDB.status == "processing",
        )
        processing_jobs = list(self.db.scalars(processing_statement).all())
        unresolved_jobs: list[dict] = []
        timeout_seconds = getattr(settings, "VIDEO_GENERATION_TIMEOUT_SECONDS", 900)

        for p_job in processing_jobs:
            # 2a. If the job is with fal.ai and has a provider_request_id, attempt safe cancellation
            # at the provider before modifying or failing anything locally.
            if p_job.provider == "fal" and p_job.provider_request_id:
                try:
                    from backend.providers.fal import FalVideoProvider
                    FalVideoProvider.cancel_request(
                        model_id=p_job.model,
                        request_id=p_job.provider_request_id,
                    )
                except Exception as cancel_err:
                    logger.warning(
                        "Provider cancellation failed for processing job %s: %s",
                        p_job.id,
                        cancel_err,
                    )
                    # The provider may still be running. Do NOT mark failed/cancelled locally!
                    unresolved_jobs.append({
                        "job_id": p_job.id,
                        "model": p_job.model,
                        "provider": p_job.provider,
                        "reason": f"Provider cancellation failed ({cancel_err})",
                    })
                    continue

                p_job.status = "cancelled"
                p_job.error = "Cancelled due to account deletion."
                p_job.completed_at = now
                self.db.flush()
                self._safe_refund_job(p_job.id, "cancelled")
                logger.info("Successfully cancelled active provider job %s during account deletion", p_job.id)
                continue

            # 2b. Stale job recovery: if the job has NO provider_request_id and exceeded timeout threshold,
            # no provider request was ever accepted by any external provider, so the provider cannot be running.
            job_started = p_job.started_at or p_job.created_at
            if job_started is not None:
                if job_started.tzinfo is None:
                    job_started = job_started.replace(tzinfo=timezone.utc)
                elapsed_seconds = (now - job_started).total_seconds()
            else:
                elapsed_seconds = 0.0

            if p_job.provider_request_id is None and elapsed_seconds > timeout_seconds:
                p_job.status = "failed"
                p_job.error = "Generation timed out before provider request was accepted."
                p_job.completed_at = now
                self.db.flush()
                self._safe_refund_job(p_job.id, "stale")
                logger.info("Safely timed out orphaned job %s with no provider request", p_job.id)
                continue

            # 2c. Job is actively running or could still be running on provider. Do not mark failed solely to unblock deletion!
            unresolved_jobs.append({
                "job_id": p_job.id,
                "model": p_job.model,
                "provider": p_job.provider,
                "elapsed_seconds": int(elapsed_seconds),
                "reason": "Job is actively processing with provider",
            })

        if unresolved_jobs:
            job_descriptions = [
                f"Job {j['job_id']} ({j['model']} on {j['provider']}) - {j['reason']}"
                for j in unresolved_jobs
            ]
            detailed_msg = (
                f"Cannot delete account while {len(unresolved_jobs)} video generation(s) are actively processing: "
                f"{'; '.join(job_descriptions)}. "
                "To prevent duplicate charges or orphaned generation costs, please wait for active generations to complete "
                "or cancel them before retrying account deletion."
            )
            raise ActiveGenerationsProcessingError(detailed_msg, active_jobs=unresolved_jobs)

        # 3. Handle queued jobs: cancel them and refund credits
        queued_statement = select(VideoJobDB).where(
            VideoJobDB.user_id == user.id,
            VideoJobDB.status == "queued",
        )
        queued_jobs = list(self.db.scalars(queued_statement).all())
        for q_job in queued_jobs:
            q_job.status = "cancelled"
            q_job.error = "Cancelled due to account deletion."
            q_job.completed_at = now

        if queued_jobs:
            self.db.flush()
            for q_job in queued_jobs:
                # Refund charged credits if any
                self._safe_refund_job(q_job.id, "queued")


        # 4. Safely clean media files from all user jobs with path traversal protection
        all_jobs_statement = select(VideoJobDB).where(
            VideoJobDB.user_id == user.id,
        )
        all_jobs = list(self.db.scalars(all_jobs_statement).all())
        for job in all_jobs:
            if job.image_path:
                _safe_delete_file(job.image_path)
                job.image_path = None
            if job.output_path:
                _safe_delete_file(job.output_path)
                job.output_path = None
            # Scrub prompt text to minimize stored personal data
            job.prompt = "[Deleted account]"

        # 5. Cancel active subscription if present
        sub_statement = select(UserSubscriptionDB).where(
            UserSubscriptionDB.user_id == user.id,
            UserSubscriptionDB.status == "active",
        )
        active_subscriptions = list(self.db.scalars(sub_statement).all())
        for sub in active_subscriptions:
            sub.status = "cancelled"
            sub.cancelled_at = now
            sub.updated_at = now

        # 6. Zero out remaining credit balance (credit ledger is preserved for audit compliance)
        credit_account = self.db.get(UserCreditAccountDB, user.id)
        if credit_account:
            credit_account.balance_microcredits = 0
            credit_account.updated_at = now

        # 6b. Record privacy-preserving welcome-bonus tombstones before unlinking
        # OAuth identities and anonymizing user PII so deleted identities cannot
        # re-register to harvest repeat welcome credits.
        had_welcome_bonus = (
            self.db.scalar(
                select(CreditLedgerEntryDB.id)
                .where(
                    CreditLedgerEntryDB.user_id == user.id,
                    CreditLedgerEntryDB.entry_type == "welcome_bonus",
                )
                .limit(1)
            )
            is not None
        )
        if had_welcome_bonus:
            linked_oauth = list(
                self.db.scalars(
                    select(UserOAuthAccountDB).where(
                        UserOAuthAccountDB.user_id == user.id
                    )
                ).all()
            )
            record_welcome_bonus_tombstones(
                self.db,
                email=user.email,
                oauth_identities=[
                    (oa.provider, oa.provider_user_id) for oa in linked_oauth
                ],
            )

        # 7. Unlink / delete linked OAuth identities
        self.db.execute(
            delete(UserOAuthAccountDB).where(
                UserOAuthAccountDB.user_id == user.id
            )
        )

        # 8. Anonymize user PII and deactivate account
        # Deactivating (is_active = False) immediately revokes all existing sessions/JWTs
        user.is_active = False
        user.email = f"deleted_{user.id}@deleted.local"
        user.password_hash = None
        user.updated_at = now

        # 9. Commit the entire transaction atomically
        self.db.commit()
        logger.info("Successfully completed account deletion and data scrubbing for user %s", user.id)
