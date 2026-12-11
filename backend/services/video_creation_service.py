from decimal import Decimal
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from backend.config import settings
from backend.api.errors import VideoConcurrencyLimitExceeded
from backend.database.models import CreditLedgerEntryDB, UserCreditAccountDB, VideoJobDB
from backend.services.credit_service import CreditService
from backend.services.job_manager import JobManager
from backend.services.pricing_service import PricingService
from backend.services.subscription_service import SubscriptionService


class VideoCreationService:
    """
    Orchestrates pricing, credit charging, and video job creation.

    All operations use the same SQLAlchemy session so the caller's
    transaction can commit or roll back the entire operation atomically.
    """

    def __init__(self, db: Session):
        self.db = db
        self.pricing_service = PricingService(db)
        self.credit_service = CreditService(db)
        self.job_manager = JobManager(db)
        self.subscription_service = SubscriptionService(db)

    def get_effective_concurrency_limit(self, user_id: str) -> int:
        """Return the user's effective concurrency limit based on active subscription."""
        return self.subscription_service.get_user_concurrency_limit(user_id)

    def get_active_job_count(self, user_id: str) -> int:
        """
        Count active video jobs for user.
        Active states: 'queued' and 'processing'.
        Terminal states ('completed', 'failed', 'cancelled') do not consume capacity.
        """
        return self.db.scalar(
            select(func.count())
            .select_from(VideoJobDB)
            .where(
                VideoJobDB.user_id == user_id,
                VideoJobDB.status.in_(["queued", "processing"]),
            )
        ) or 0

    def _resolve_existing_idempotent_job(
        self,
        user_id: str,
        idempotency_key: str,
    ) -> tuple[VideoJobDB, Decimal, int] | None:
        existing_job = self.job_manager.get_job_by_idempotency_key(
            user_id=user_id,
            idempotency_key=idempotency_key,
        )
        if existing_job is None:
            return None

        charges = list(
            self.db.scalars(
                select(CreditLedgerEntryDB).where(
                    CreditLedgerEntryDB.user_id == user_id,
                    CreditLedgerEntryDB.reference_id == existing_job.id,
                    CreditLedgerEntryDB.entry_type == "generation",
                )
            ).all()
        )
        charged_microcredits = (
            abs(charges[0].amount_microcredits)
            if charges
            else (existing_job.estimated_cost_usd_micros or 0)
        )
        customer_value = (
            Decimal(charged_microcredits) / Decimal("10000")
        )
        return existing_job, customer_value, charged_microcredits

    def create_video_job(
        self,
        user_id: str,
        prompt: str,
        provider: str,
        model: str,
        duration_seconds: int,
        image_path: str | None = None,
        generation_mode: str = "text-to-video",
        generation_settings: dict | None = None,
        idempotency_key: str | None = None,
    ) -> tuple[VideoJobDB, Decimal, int]:
        """
        Calculate the generation price, charge credits, and create
        the video job using the same database transaction.

        Returns:
            (
                video_job,
                customer_value_usd,
                charged_microcredits,
            )
        """

        generation_settings = dict(generation_settings or {})
        clean_idempotency_key = (idempotency_key or "").strip() or None
        if clean_idempotency_key:
            existing = self._resolve_existing_idempotent_job(
                user_id=user_id,
                idempotency_key=clean_idempotency_key,
            )
            if existing is not None:
                return existing

            generation_settings["idempotency_key"] = clean_idempotency_key

        resolution = generation_settings.get("resolution")
        aspect_ratio = generation_settings.get("aspect_ratio")
        generate_audio = generation_settings.get("generate_audio")
        _, provider_cost, customer_value, pricing = (
            self.pricing_service.estimate_request(
                provider=provider,
                model=model,
                generation_mode=generation_mode,
                duration_seconds=duration_seconds,
                resolution=resolution,
                aspect_ratio=aspect_ratio,
                generate_audio=generate_audio,
            )
        )

        if pricing.currency != "USD":
            raise ValueError(
                f"Unsupported pricing currency: {pricing.currency}"
            )

        provider_cost_micros = int(
            (provider_cost * Decimal("1000000")).quantize(Decimal("1"))
        )
        if provider_cost > Decimal(str(settings.VIDEO_MAX_JOB_COST_USD)):
            raise ValueError(
                "Estimated provider cost exceeds the per-job testing budget."
            )

        now = datetime.now(timezone.utc)
        # Ensure user credit account exists so locking row is present
        self.credit_service.repository.create_account(user_id)

        # Serialize concurrent monthly-budget & active-concurrency operations per user.
        dialect_name = (
            self.db.bind.dialect.name
            if self.db.bind is not None
            else ""
        )
        if dialect_name == "sqlite":
            self.db.execute(
                update(UserCreditAccountDB)
                .where(UserCreditAccountDB.user_id == user_id)
                .values(
                    balance_microcredits=UserCreditAccountDB.balance_microcredits
                )
            )
        else:
            self.db.execute(
                select(UserCreditAccountDB.user_id)
                .where(UserCreditAccountDB.user_id == user_id)
                .with_for_update()
            ).scalar_one_or_none()

        # Re-check idempotency key while holding the per-user lock so concurrent
        # duplicate submissions cannot both pass the pre-lock check and double-charge.
        if clean_idempotency_key:
            existing = self._resolve_existing_idempotent_job(
                user_id=user_id,
                idempotency_key=clean_idempotency_key,
            )
            if existing is not None:
                return existing

        # Enforce video generation concurrency limits before accepting the job
        concurrency_limit = self.get_effective_concurrency_limit(user_id)
        active_jobs = self.get_active_job_count(user_id)
        if active_jobs >= concurrency_limit:
            raise VideoConcurrencyLimitExceeded(concurrency_limit)
        month_start = now.replace(
            day=1, hour=0, minute=0, second=0, microsecond=0
        )
        monthly_cost = self.db.scalar(
            select(func.coalesce(func.sum(VideoJobDB.estimated_cost_usd_micros), 0))
            .where(
                VideoJobDB.user_id == user_id,
                VideoJobDB.created_at >= month_start,
            )
        )
        monthly_limit_micros = int(
            Decimal(str(settings.VIDEO_MAX_USER_MONTHLY_COST_USD))
            * Decimal("1000000")
        )
        if int(monthly_cost or 0) + provider_cost_micros > monthly_limit_micros:
            raise ValueError(
                "Estimated provider cost exceeds the monthly testing budget."
            )

        charged_microcredits = self.credit_service.dollars_to_microcredits(
            customer_value
        )

        job_id = str(uuid4())

        job = self.job_manager.create_job_with_id(
            job_id=job_id,
            user_id=user_id,
            prompt=prompt,
            provider=provider,
            model=model,
            duration_seconds=duration_seconds,
            image_path=image_path,
            generation_settings=generation_settings,
            estimated_cost_usd_micros=provider_cost_micros,
            cost_status="estimated",
        )

        self.credit_service.charge_credits(
            user_id=user_id,
            amount_microcredits=charged_microcredits,
            reference_id=job_id,
            description=(
                f"Video generation: "
                f"{provider}/{model} "
                f"({duration_seconds}s)"
            ),
        )

        return (
            job,
            customer_value,
            charged_microcredits,
        )