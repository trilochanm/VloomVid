from datetime import datetime, timezone

from sqlalchemy import func, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.orm.util import identity_key
from uuid import NAMESPACE_URL, uuid4, uuid5

from backend.database.models import (
    ModelPricingDB,
    PlanDB,
    PlanPriceDB,
    VideoJobDB,
    UserCreditAccountDB,
    CreditLedgerEntryDB,
    UserSubscriptionDB,
)


class VideoJobRepository:
    """
    Handles all database operations for video jobs.

    Business logic should not directly depend on SQLAlchemy.
    """

    def __init__(self, db: Session):
        self.db = db

    # ---------------------------------------------------------
    # CREATE JOB
    # ---------------------------------------------------------

    def create(
        self,
        job_id: str,
        user_id: str,
        prompt: str,
        provider: str,
        model: str,
        duration_seconds: int,
        status: str = "queued",
        image_path: str | None = None,
        generation_settings: dict | None = None,
        estimated_cost_usd_micros: int | None = None,
        cost_status: str = "unavailable",

    ) -> VideoJobDB:

        job = VideoJobDB(
            id=job_id,
            user_id=user_id,
            prompt=prompt,
            provider=provider,
            model=model,
            status=status,
            duration_seconds=duration_seconds,
            image_path=image_path,
            generation_settings=generation_settings or {},
            estimated_cost_usd_micros=estimated_cost_usd_micros,
            cost_status=cost_status,
        )

        self.db.add(job)
        self.db.flush()
        self.db.refresh(job)

        return job

    def mark_cancelled(
        self,
        job_id: str,
        *,
        commit: bool = True,
    ) -> VideoJobDB:
        result = self.db.execute(
            update(VideoJobDB)
            .where(
                VideoJobDB.id == job_id,
                VideoJobDB.status.in_(("queued", "processing")),
            )
            .values(
                status="cancelled",
                error="Cancelled by user.",
                completed_at=datetime.now(timezone.utc),
            )
        )
        if result.rowcount != 1:
            job = self.get(job_id)
            if job is None:
                raise ValueError(f"Video job not found: {job_id}")
            raise ValueError(
                f"Video job cannot be cancelled from status {job.status}."
            )
        job = self.get(job_id)
        if job is None:
            raise ValueError(f"Video job not found: {job_id}")
        if commit:
            self.db.commit()
            self.db.refresh(job)
        else:
            self.db.flush()
            self.db.expire(job)
            job = self.get(job_id)
            if job is None:
                raise ValueError(f"Video job not found: {job_id}")
        return job


    def get_by_id(
        self,
        job_id: str,
    ) -> VideoJobDB | None:
        """
        Retrieve a video-generation job by ID.
        """
        return self.db.execute(
            select(VideoJobDB).where(
                VideoJobDB.id == job_id
            )
        ).scalar_one_or_none()

    # ---------------------------------------------------------
    # GET JOB
    # ---------------------------------------------------------

    def get(
        self,
        job_id: str,
    ) -> VideoJobDB | None:

        statement = select(VideoJobDB).where(
            VideoJobDB.id == job_id
        )

        return self.db.scalar(statement)

    # ---------------------------------------------------------
    # GET JOB FOR USER
    # ---------------------------------------------------------

    def get_for_user(
        self,
        job_id: str,
        user_id: str,
    ) -> VideoJobDB | None:

        statement = select(VideoJobDB).where(
            VideoJobDB.id == job_id,
            VideoJobDB.user_id == user_id,
        )

        return self.db.scalar(statement)

    def list_for_user(
        self,
        user_id: str,
        limit: int = 20,
        offset: int = 0,
    ) -> list[VideoJobDB]:
        statement = (
            select(VideoJobDB)
            .where(VideoJobDB.user_id == user_id)
            .order_by(VideoJobDB.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
        return list(self.db.scalars(statement).all())

    def count_for_user(
        self,
        user_id: str,
    ) -> int:
        statement = (
            select(func.count())
            .select_from(VideoJobDB)
            .where(VideoJobDB.user_id == user_id)
        )
        return self.db.scalar(statement) or 0

    # ---------------------------------------------------------
    # UPDATE STATUS
    # ---------------------------------------------------------

    def update_status(
        self,
        job_id: str,
        status: str,
    ) -> VideoJobDB:

        job = self.get(job_id)

        if job is None:
            raise ValueError(
                f"Video job not found: {job_id}"
            )

        job.status = status

        self.db.commit()
        self.db.refresh(job)

        return job

    # ---------------------------------------------------------
    # START JOB
    # ---------------------------------------------------------

    def mark_processing(
        self,
        job_id: str,
    ) -> VideoJobDB:

        result = self.db.execute(
            update(VideoJobDB)
            .where(
                VideoJobDB.id == job_id,
                VideoJobDB.status == "queued",
            )
            .values(
                status="processing",
                started_at=datetime.now(timezone.utc),
            )
        )
        if result.rowcount != 1:
            job = self.get(job_id)
            if job is None:
                raise ValueError(f"Video job not found: {job_id}")
            raise ValueError(
                f"Video job cannot be started from status {job.status}."
            )
        self.db.commit()
        job = self.get(job_id)
        if job is None:
            raise ValueError(f"Video job not found: {job_id}")
        self.db.refresh(job)
        return job

    # ---------------------------------------------------------
    # COMPLETE JOB
    # ---------------------------------------------------------

    def mark_completed(
        self,
        job_id: str,
        output_path: str,
        *,
        latency_ms: int | None = None,
    ) -> VideoJobDB:

        result = self.db.execute(
            update(VideoJobDB)
            .where(
                VideoJobDB.id == job_id,
                VideoJobDB.status == "processing",
            )
            .values(
                status="completed",
                output_path=output_path,
                latency_ms=latency_ms,
                completed_at=datetime.now(timezone.utc),
            )
        )
        if result.rowcount != 1:
            job = self.get(job_id)
            if job is None:
                raise ValueError(f"Video job not found: {job_id}")
            raise ValueError(
                f"Video job cannot be completed from status {job.status}."
            )
        self.db.commit()
        job = self.get(job_id)
        if job is None:
            raise ValueError(f"Video job not found: {job_id}")
        self.db.refresh(job)
        return job

    def set_provider_request_id(
        self,
        job_id: str,
        request_id: str,
    ) -> VideoJobDB:
        result = self.db.execute(
            update(VideoJobDB)
            .where(
                VideoJobDB.id == job_id,
                VideoJobDB.status == "processing",
            )
            .values(provider_request_id=request_id)
        )
        if result.rowcount != 1:
            job = self.get(job_id)
            if job is None:
                raise ValueError(f"Video job not found: {job_id}")
            raise ValueError(
                f"Video job cannot accept a provider request from status {job.status}."
            )
        self.db.commit()
        job = self.get(job_id)
        if job is None:
            raise ValueError(f"Video job not found: {job_id}")
        self.db.refresh(job)
        return job

    # ---------------------------------------------------------
    # FAIL JOB
    # ---------------------------------------------------------

    def mark_failed(
        self,
        job_id: str,
        error: str,
        *,
        commit: bool = True,
    ) -> VideoJobDB:

        result = self.db.execute(
            update(VideoJobDB)
            .where(
                VideoJobDB.id == job_id,
                VideoJobDB.status.in_(("queued", "processing")),
            )
            .values(
                status="failed",
                error=error,
                completed_at=datetime.now(timezone.utc),
            )
        )
        if result.rowcount != 1:
            job = self.get(job_id)
            if job is None:
                raise ValueError(f"Video job not found: {job_id}")
            raise ValueError(
                f"Video job cannot fail from status {job.status}."
            )

        job = self.get(job_id)
        if job is None:
            raise ValueError(f"Video job not found: {job_id}")

        if commit:
            self.db.commit()
            self.db.refresh(job)
        else:
            self.db.flush()

        return job

    # ---------------------------------------------------------
    # GET NEXT QUEUED JOB
    # ---------------------------------------------------------

    def claim_next_queued_job(
        self,
    ) -> VideoJobDB | None:
        """
        Atomically claim and mark the next queued job as processing.

        PostgreSQL uses a row-locking transaction with SKIP LOCKED to prevent
        competing workers from claiming the same job. SQLite does not provide
        row-level locking, so the claim is a single UPDATE statement on the
        oldest queued row and returns that exact row's ID.
        """

        dialect_name = self.db.bind.dialect.name if self.db.bind is not None else ""
        now = datetime.now(timezone.utc)

        if dialect_name == "postgresql":
            statement = (
                select(VideoJobDB)
                .where(VideoJobDB.status == "queued")
                .order_by(VideoJobDB.created_at.asc())
                .with_for_update(skip_locked=True)
                .limit(1)
            )

            job = self.db.execute(statement).scalars().first()

            if job is None:
                return None

            job.status = "processing"
            job.started_at = now
            self.db.commit()
            self.db.refresh(job)
            return job

        statement = text(
            """
            UPDATE video_jobs
            SET status = :status, started_at = :started_at
            WHERE id = (
                SELECT id
                FROM video_jobs
                WHERE status = :queued_status
                ORDER BY created_at ASC
                LIMIT 1
            )
            RETURNING id
            """
        )

        result = self.db.execute(
            statement,
            {
                "status": "processing",
                "started_at": now,
                "queued_status": "queued",
            },
        )

        claimed_id = result.scalar_one_or_none()
        if claimed_id is None:
            self.db.rollback()
            return None

        self.db.commit()

        return self.db.execute(
            select(VideoJobDB).where(VideoJobDB.id == claimed_id)
        ).scalar_one()

    def get_next_queued(
        self,
    ) -> VideoJobDB | None:
        """
        Backward-compatible helper. Prefer claim_next_queued_job for worker
        processing because it performs the queue claim atomically.
        """

        return self.db.execute(
            select(VideoJobDB)
            .where(VideoJobDB.status == "queued")
            .order_by(VideoJobDB.created_at.asc())
            .limit(1)
        ).scalars().first()

    # ---------------------------------------------------------
    # DELETE JOB
    # ---------------------------------------------------------

    def requeue_job(self, job_id: str) -> VideoJobDB:
        """Reset an interrupted processing job back to queued state."""
        result = self.db.execute(
            update(VideoJobDB)
            .where(
                VideoJobDB.id == job_id,
                VideoJobDB.status == "processing",
            )
            .values(
                status="queued",
                started_at=None,
            )
        )
        if result.rowcount != 1:
            job = self.get(job_id)
            if job is None:
                raise ValueError(f"Video job not found: {job_id}")
            raise ValueError(
                f"Video job cannot be requeued from status {job.status}."
            )
        self.db.commit()
        job = self.get(job_id)
        if job is None:
            raise ValueError(f"Video job not found: {job_id}")
        self.db.refresh(job)
        return job

    def list_processing_jobs(self) -> list[VideoJobDB]:
        statement = select(VideoJobDB).where(VideoJobDB.status == "processing")
        return list(self.db.scalars(statement).all())

    def get_by_idempotency_key(
        self,
        user_id: str,
        idempotency_key: str,
    ) -> VideoJobDB | None:
        if not idempotency_key or not idempotency_key.strip():
            return None
        key = idempotency_key.strip()
        statement = (
            select(VideoJobDB)
            .where(VideoJobDB.user_id == user_id)
            .order_by(VideoJobDB.created_at.desc())
            .limit(100)
        )
        candidates = self.db.scalars(statement).all()
        for job in candidates:
            if isinstance(job.generation_settings, dict):
                if job.generation_settings.get("idempotency_key") == key:
                    return job
        return None

    def delete(
        self,
        job_id: str,
    ) -> bool:

        job = self.get(job_id)

        if job is None:
            return False

        self.db.delete(job)
        self.db.commit()

        return True


class PlanRepository:
    """
    Handles database operations for SaaS subscription plans.
    """

    def __init__(self, db: Session):
        self.db = db

    # ---------------------------------------------------------
    # CREATE PLAN
    # ---------------------------------------------------------

    def create(
        self,
        plan_id: str,
        name: str,
        monthly_credits: int,
        price_cents: int = 0,
        is_active: bool = True,
    ) -> PlanDB:

        plan = PlanDB(
            id=plan_id,
            name=name,
            monthly_credits=monthly_credits,
            price_cents=price_cents,
            is_active=is_active,
        )

        self.db.add(plan)
        self.db.commit()
        self.db.refresh(plan)

        return plan

    # ---------------------------------------------------------
    # GET BY ID
    # ---------------------------------------------------------

    def get_by_id(
        self,
        plan_id: str,
    ) -> PlanDB | None:

        statement = select(PlanDB).where(
            PlanDB.id == plan_id
        )

        return self.db.scalar(statement)

    # ---------------------------------------------------------
    # GET BY NAME
    # ---------------------------------------------------------

    def get_by_name(
        self,
        name: str,
    ) -> PlanDB | None:

        statement = select(PlanDB).where(
            PlanDB.name == name
        )

        return self.db.scalar(statement)

    # ---------------------------------------------------------
    # LIST ACTIVE PLANS
    # ---------------------------------------------------------

    def get_active_plans(self) -> list[PlanDB]:

        statement = (
            select(PlanDB)
            .where(
                PlanDB.is_active.is_(True)
            )
            .order_by(
                PlanDB.monthly_credits.asc()
            )
        )

        return list(
            self.db.scalars(statement).all()
        )

    def get_prices_for_plan(
        self,
        plan_id: str,
        *,
        active_only: bool = True,
    ) -> list[PlanPriceDB]:
        statement = select(PlanPriceDB).where(
            PlanPriceDB.plan_id == plan_id
        )
        if active_only:
            statement = statement.where(
                PlanPriceDB.is_active.is_(True)
            )
        statement = statement.order_by(
            PlanPriceDB.billing_interval.asc(),
            PlanPriceDB.version.desc(),
        )
        return list(self.db.scalars(statement).all())

    def create_price(
        self,
        *,
        plan_id: str,
        billing_interval: str,
        amount_cents: int,
        monthly_credit_release: int,
        currency: str = "USD",
        is_active: bool = True,
        version: int | None = None,
    ) -> PlanPriceDB:
        if billing_interval not in {"monthly", "annual"}:
            raise ValueError(
                "Billing interval must be 'monthly' or 'annual'."
            )
        if amount_cents <= 0:
            raise ValueError(
                "Plan price must be greater than zero."
            )
        if monthly_credit_release < 0:
            raise ValueError(
                "Monthly credit release cannot be negative."
            )
        if (
            len(currency) != 3
            or not currency.isalpha()
            or currency != currency.upper()
        ):
            raise ValueError(
                "Currency must be a three-letter uppercase code."
            )
        if self.get_by_id(plan_id) is None:
            raise ValueError(f"Plan not found: {plan_id}")

        if version is None:
            latest_version = self.db.scalar(
                select(func.max(PlanPriceDB.version)).where(
                    PlanPriceDB.plan_id == plan_id,
                    PlanPriceDB.billing_interval == billing_interval,
                )
            )
            version = (latest_version or 0) + 1
        elif version <= 0:
            raise ValueError("Plan price version must be positive.")

        price = PlanPriceDB(
            id=str(uuid4()),
            plan_id=plan_id,
            billing_interval=billing_interval,
            amount_cents=amount_cents,
            currency=currency,
            monthly_credit_release=monthly_credit_release,
            is_active=is_active,
            version=version,
        )
        self.db.add(price)
        self.db.commit()
        self.db.refresh(price)
        return price

    # ---------------------------------------------------------
    # UPDATE PLAN
    # ---------------------------------------------------------

    def update(
        self,
        plan_id: str,
        *,
        monthly_credits: int | None = None,
        price_cents: int | None = None,
        is_active: bool | None = None,
    ) -> PlanDB | None:

        plan = self.get_by_id(plan_id)

        if plan is None:
            return None

        if monthly_credits is not None:
            plan.monthly_credits = monthly_credits

        if price_cents is not None:
            plan.price_cents = price_cents

        if is_active is not None:
            plan.is_active = is_active

        self.db.commit()
        self.db.refresh(plan)

        return plan

    # ---------------------------------------------------------
    # DELETE PLAN
    # ---------------------------------------------------------

    def delete(
        self,
        plan_id: str,
    ) -> bool:

        plan = self.get_by_id(plan_id)

        if plan is None:
            return False

        self.db.delete(plan)
        self.db.commit()

        return True


class ModelPricingRepository:
    """
    Handles database operations for provider/model pricing.
    """

    def __init__(self, db: Session):
        self.db = db

    # ---------------------------------------------------------
    # CREATE
    # ---------------------------------------------------------

    def create(
        self,
        pricing_id: str,
        provider: str,
        model: str,
        input_type: str,
        output_type: str,
        billing_unit: str,
        billing_quantity: int,
        price_usd_micros: int,
        is_active: bool = True,
        generation_mode: str = "text-to-video",
        currency: str = "USD",
        effective_at=None,
        source: str = "Existing configured pricing",
        pricing_parameters: dict | None = None,
    ) -> ModelPricingDB:

        pricing = ModelPricingDB(
            id=pricing_id,
            provider=provider,
            model=model,
            input_type=input_type,
            output_type=output_type,
            billing_unit=billing_unit,
            billing_quantity=billing_quantity,
            price_usd_micros=price_usd_micros,
            is_active=is_active,
            generation_mode=generation_mode,
            currency=currency,
            effective_at=effective_at or datetime.now(timezone.utc),
            source=source,
            pricing_parameters=pricing_parameters or {},
        )

        self.db.add(pricing)
        self.db.commit()
        self.db.refresh(pricing)

        return pricing

    # ---------------------------------------------------------
    # GET BY ID
    # ---------------------------------------------------------

    def get_by_id(
        self,
        pricing_id: str,
    ) -> ModelPricingDB | None:

        statement = select(ModelPricingDB).where(
            ModelPricingDB.id == pricing_id
        )

        return self.db.scalar(statement)

    # ---------------------------------------------------------
    # GET BY PROVIDER + MODEL
    # ---------------------------------------------------------

    def get_by_provider_model(
        self,
        provider: str,
        model: str,
        generation_mode: str | None = None,
    ) -> ModelPricingDB | None:

        filters = [
            ModelPricingDB.provider == provider,
            ModelPricingDB.model == model,
            ModelPricingDB.is_active.is_(True),
        ]
        if generation_mode is not None:
            filters.append(
                ModelPricingDB.generation_mode == generation_mode
            )
        statement = (
            select(ModelPricingDB)
            .where(*filters)
            .order_by(ModelPricingDB.effective_at.desc())
            .limit(1)
        )

        return self.db.scalar(statement)

    # ---------------------------------------------------------
    # LIST ACTIVE PRICING
    # ---------------------------------------------------------

    def get_active_pricing(
        self,
    ) -> list[ModelPricingDB]:

        statement = (
            select(ModelPricingDB)
            .where(
                ModelPricingDB.is_active.is_(True)
            )
            .order_by(
                ModelPricingDB.provider.asc(),
                ModelPricingDB.model.asc(),
            )
        )

        return list(
            self.db.scalars(statement).all()
        )

    # ---------------------------------------------------------
    # UPDATE
    # ---------------------------------------------------------

    def update(
        self,
        pricing_id: str,
        *,
        model: str | None = None,
        price_usd_micros: int | None = None,
        is_active: bool | None = None,
        generation_mode: str | None = None,
        currency: str | None = None,
        effective_at=None,
        source: str | None = None,
        pricing_parameters: dict | None = None,
    ) -> ModelPricingDB | None:

        pricing = self.get_by_id(pricing_id)

        if pricing is None:
            return None

        if model is not None:
            pricing.model = model

        if price_usd_micros is not None:
            pricing.price_usd_micros = price_usd_micros

        if is_active is not None:
            pricing.is_active = is_active
        if generation_mode is not None:
            pricing.generation_mode = generation_mode
        if currency is not None:
            pricing.currency = currency
        if effective_at is not None:
            pricing.effective_at = effective_at
        if source is not None:
            pricing.source = source
        if pricing_parameters is not None:
            pricing.pricing_parameters = pricing_parameters

        self.db.commit()
        self.db.refresh(pricing)

        return pricing

    # ---------------------------------------------------------
    # DELETE
    # ---------------------------------------------------------

    def delete(
        self,
        pricing_id: str,
    ) -> bool:

        pricing = self.get_by_id(pricing_id)

        if pricing is None:
            return False

        self.db.delete(pricing)
        self.db.commit()

        return True

class CreditRepository:
    """
    Handles user credit accounts and immutable credit ledger entries.
    """

    def __init__(self, db: Session):
        self.db = db

    # ---------------------------------------------------------
    # GET ACCOUNT
    # ---------------------------------------------------------

    def get_account(
        self,
        user_id: str,
    ) -> UserCreditAccountDB | None:

        statement = select(
            UserCreditAccountDB
        ).where(
            UserCreditAccountDB.user_id == user_id
        )

        return self.db.scalar(statement)

    def _expire_cached_account(self, user_id: str) -> None:
        """Expire only the cached UserCreditAccountDB instance for user_id if loaded."""
        key = identity_key(UserCreditAccountDB, (user_id,))
        cached = self.db.identity_map.get(key)
        if cached is not None:
            self.db.expire(cached)

    def _ensure_sqlite_outer_transaction(self) -> None:
        """Ensure SQLite has an active outer BEGIN before SAVEPOINT.

        Python's sqlite3 driver does not emit BEGIN on SELECT statements, so
        issuing SAVEPOINT / RELEASE SAVEPOINT without an active outer BEGIN
        would prematurely commit to SQLite before the caller commits.
        """
        conn = self.db.connection()
        if conn.dialect.name != "sqlite":
            return
        driver_conn = getattr(conn.connection, "driver_connection", None)
        if driver_conn is not None and not getattr(driver_conn, "in_transaction", True):
            conn.exec_driver_sql("BEGIN")

    @staticmethod
    def _validate_matching_ledger_entry(
        existing: CreditLedgerEntryDB,
        *,
        entry_id: str,
        user_id: str,
        amount_microcredits: int,
        entry_type: str,
        reference_id: str | None,
    ) -> None:
        if (
            existing.user_id != user_id
            or existing.amount_microcredits != amount_microcredits
            or existing.entry_type != entry_type
            or existing.reference_id != reference_id
        ):
            raise ValueError(
                f"Conflicting credit ledger entry for id {entry_id}."
            )

    # ---------------------------------------------------------
    # CREATE ACCOUNT
    # ---------------------------------------------------------

    def create_account(
        self,
        user_id: str,
    ) -> UserCreditAccountDB:

        existing = self.get_account(user_id)

        if existing is not None:
            return existing

        account = UserCreditAccountDB(
            user_id=user_id,
            balance_microcredits=0,
        )

        try:
            self._ensure_sqlite_outer_transaction()
            with self.db.begin_nested():
                self.db.add(account)
                self.db.flush()
        except IntegrityError:
            existing = self.get_account(user_id)
            if existing is None:
                raise
            return existing

        self.db.refresh(account)

        return account

    # ---------------------------------------------------------
    # GET BALANCE
    # ---------------------------------------------------------

    def get_balance(
        self,
        user_id: str,
    ) -> int:

        account = self.get_account(user_id)

        if account is None:
            return 0

        return account.balance_microcredits

    # ---------------------------------------------------------
    # ADD CREDITS
    # ---------------------------------------------------------

    def add_credits(
        self,
        user_id: str,
        amount_microcredits: int,
        entry_type: str,
        reference_id: str | None = None,
        description: str | None = None,
        entry_id: str | None = None,
    ) -> CreditLedgerEntryDB:

        if amount_microcredits <= 0:
            raise ValueError(
                "Credit amount must be greater than zero."
            )

        resolved_entry_id = entry_id or str(uuid4())

        if entry_id is not None:
            existing_entry = self.db.get(
                CreditLedgerEntryDB,
                resolved_entry_id,
            )
            if existing_entry is not None:
                self._validate_matching_ledger_entry(
                    existing_entry,
                    entry_id=resolved_entry_id,
                    user_id=user_id,
                    amount_microcredits=amount_microcredits,
                    entry_type=entry_type,
                    reference_id=reference_id,
                )
                return existing_entry

        self.create_account(user_id)

        entry = CreditLedgerEntryDB(
            id=resolved_entry_id,
            user_id=user_id,
            amount_microcredits=amount_microcredits,
            entry_type=entry_type,
            reference_id=reference_id,
            description=description,
        )

        now = datetime.now(timezone.utc)

        try:
            self._ensure_sqlite_outer_transaction()
            with self.db.begin_nested():
                self.db.add(entry)
                self.db.flush()

                result = self.db.execute(
                    update(UserCreditAccountDB)
                    .where(UserCreditAccountDB.user_id == user_id)
                    .values(
                        balance_microcredits=(
                            UserCreditAccountDB.balance_microcredits
                            + amount_microcredits
                        ),
                        updated_at=now,
                    )
                    .execution_options(synchronize_session=False)
                )

                if result.rowcount != 1:
                    raise RuntimeError(
                        f"Expected to update one credit account for user {user_id}, "
                        f"updated {result.rowcount}."
                    )
        except IntegrityError:
            if entry_id is None:
                raise
            existing_entry = self.db.get(
                CreditLedgerEntryDB,
                resolved_entry_id,
            )
            if existing_entry is None:
                raise
            self._validate_matching_ledger_entry(
                existing_entry,
                entry_id=resolved_entry_id,
                user_id=user_id,
                amount_microcredits=amount_microcredits,
                entry_type=entry_type,
                reference_id=reference_id,
            )
            return existing_entry

        self._expire_cached_account(user_id)
        self.db.refresh(entry)

        return entry

    # ---------------------------------------------------------
    # DEDUCT CREDITS
    # ---------------------------------------------------------

    def deduct_credits(
        self,
        user_id: str,
        amount_microcredits: int,
        entry_type: str,
        reference_id: str | None = None,
        description: str | None = None,
        entry_id: str | None = None,
    ) -> CreditLedgerEntryDB:
        """
        Atomically deduct credits from a user's account.

        The database performs the balance check and deduction
        as one UPDATE operation, preventing the balance from
        becoming negative under concurrent requests.
        """

        if amount_microcredits <= 0:
            raise ValueError(
                "Credit amount must be greater than zero."
            )

        account = self.get_account(user_id)

        if account is None:
            raise ValueError(
                "Insufficient credits."
            )

        # ---------------------------------------------------------
        # ATOMIC BALANCE CHECK + DEDUCTION
        # ---------------------------------------------------------

        statement = (
            update(UserCreditAccountDB)
            .where(
                UserCreditAccountDB.user_id == user_id,
                UserCreditAccountDB.balance_microcredits
                >= amount_microcredits,
            )
            .values(
                balance_microcredits=(
                    UserCreditAccountDB.balance_microcredits
                    - amount_microcredits
                ),
                updated_at=datetime.now(timezone.utc),
            )
            .execution_options(synchronize_session=False)
        )

        result = self.db.execute(statement)

        if result.rowcount != 1:
            raise ValueError(
                "Insufficient credits."
            )

        self._expire_cached_account(user_id)

        # ---------------------------------------------------------
        # CREATE LEDGER ENTRY
        # ---------------------------------------------------------

        entry = CreditLedgerEntryDB(
            id=entry_id or str(uuid4()),
            user_id=user_id,
            amount_microcredits=-amount_microcredits,
            entry_type=entry_type,
            reference_id=reference_id,
            description=description,
        )

        self.db.add(entry)

        self.db.flush()
        self.db.refresh(entry)

        return entry

    def refund_failed_generation(
        self,
        job_id: str,
    ) -> CreditLedgerEntryDB | None:
        job = self.db.scalar(
            select(VideoJobDB).where(
                VideoJobDB.id == job_id,
                VideoJobDB.status.in_(("failed", "cancelled")),
            )
        )

        if job is None:
            return None

        charges = list(
            self.db.scalars(
                select(CreditLedgerEntryDB).where(
                    CreditLedgerEntryDB.user_id == job.user_id,
                    CreditLedgerEntryDB.entry_type == "generation",
                    CreditLedgerEntryDB.reference_id == job.id,
                    CreditLedgerEntryDB.amount_microcredits < 0,
                )
            ).all()
        )

        if not charges:
            return None

        if len(charges) != 1:
            raise ValueError(
                f"Expected one generation charge for failed job {job_id}."
            )

        charge = charges[0]
        refund_amount = -charge.amount_microcredits
        refund_id = str(
            uuid5(NAMESPACE_URL, f"video-generation-refund:{job_id}")
        )

        existing_refund = self.db.get(
            CreditLedgerEntryDB,
            refund_id,
        )
        if existing_refund is not None:
            if (
                existing_refund.entry_type != "refund"
                or existing_refund.reference_id != job_id
                or existing_refund.user_id != job.user_id
                or existing_refund.amount_microcredits != refund_amount
            ):
                raise ValueError(
                    f"Conflicting refund ledger entry for job {job_id}."
                )
            return existing_refund

        refund = CreditLedgerEntryDB(
            id=refund_id,
            user_id=job.user_id,
            amount_microcredits=refund_amount,
            entry_type="refund",
            reference_id=job_id,
            description=f"Refund for failed video job {job_id}",
        )

        try:
            with self.db.begin_nested():
                self.db.add(refund)
                self.db.flush()

                result = self.db.execute(
                    update(UserCreditAccountDB)
                    .where(
                        UserCreditAccountDB.user_id == job.user_id
                    )
                    .values(
                        balance_microcredits=(
                            UserCreditAccountDB.balance_microcredits
                            + refund_amount
                        )
                    )
                )

                if result.rowcount != 1:
                    raise ValueError(
                        "Credit account not found for generation refund."
                    )
        except IntegrityError:
            existing_refund = self.db.get(
                CreditLedgerEntryDB,
                refund_id,
            )
            if existing_refund is None:
                raise
            return existing_refund

        return refund


    # ---------------------------------------------------------
    # LEDGER HISTORY
    # ---------------------------------------------------------

    def get_ledger(
        self,
        user_id: str,
    ) -> list[CreditLedgerEntryDB]:

        statement = (
            select(CreditLedgerEntryDB)
            .where(
                CreditLedgerEntryDB.user_id == user_id
            )
            .order_by(
                CreditLedgerEntryDB.created_at.desc()
            )
        )

        return list(
            self.db.scalars(statement).all()
        )

    def get_ledger_paginated(
        self,
        user_id: str,
        limit: int = 20,
        offset: int = 0,
    ) -> list[CreditLedgerEntryDB]:
        statement = (
            select(CreditLedgerEntryDB)
            .where(
                CreditLedgerEntryDB.user_id == user_id
            )
            .order_by(
                CreditLedgerEntryDB.created_at.desc()
            )
            .offset(offset)
            .limit(limit)
        )
        return list(
            self.db.scalars(statement).all()
        )

    def count_ledger_for_user(
        self,
        user_id: str,
    ) -> int:
        statement = (
            select(func.count())
            .select_from(CreditLedgerEntryDB)
            .where(CreditLedgerEntryDB.user_id == user_id)
        )
        return self.db.scalar(statement) or 0

class SubscriptionRepository:
    """
    Handles user subscription persistence.
    """

    def __init__(self, db: Session):
        self.db = db

    # ---------------------------------------------------------
    # GET BY ID
    # ---------------------------------------------------------

    def get_by_id(
        self,
        subscription_id: str,
    ) -> UserSubscriptionDB | None:

        statement = select(
            UserSubscriptionDB
        ).where(
            UserSubscriptionDB.id
            == subscription_id
        )

        return self.db.scalar(statement)

    # ---------------------------------------------------------
    # GET ACTIVE SUBSCRIPTION
    # ---------------------------------------------------------

    def get_active_for_user(
        self,
        user_id: str,
    ) -> UserSubscriptionDB | None:

        statement = (
            select(UserSubscriptionDB)
            .where(
                UserSubscriptionDB.user_id
                == user_id,
                UserSubscriptionDB.status
                == "active",
            )
            .order_by(
                UserSubscriptionDB.created_at.desc()
            )
        )

        return self.db.scalars(
            statement
        ).first()

    # ---------------------------------------------------------
    # CREATE
    # ---------------------------------------------------------

    def create(
        self,
        subscription_id: str,
        user_id: str,
        plan_id: str,
        started_at,
        current_period_start,
        current_period_end,
        status: str = "active",
    ) -> UserSubscriptionDB:

        subscription = UserSubscriptionDB(
            id=subscription_id,
            user_id=user_id,
            plan_id=plan_id,
            status=status,
            started_at=started_at,
            current_period_start=current_period_start,
            current_period_end=current_period_end,
        )

        self.db.add(subscription)
        self.db.flush()
        self.db.refresh(subscription)

        return subscription

    # ---------------------------------------------------------
    # CANCEL
    # ---------------------------------------------------------

    def cancel(
        self,
        subscription_id: str,
        cancelled_at,
    ) -> UserSubscriptionDB | None:

        subscription = self.get_by_id(
            subscription_id
        )

        if subscription is None:
            return None

        subscription.status = "cancelled"
        subscription.cancelled_at = cancelled_at

        self.db.commit()
        self.db.refresh(subscription)

        return subscription

    # ---------------------------------------------------------
    # CHANGE PLAN
    # ---------------------------------------------------------

    def change_plan(
        self,
        subscription_id: str,
        plan_id: str,
    ) -> UserSubscriptionDB | None:

        subscription = self.get_by_id(
            subscription_id
        )

        if subscription is None:
            return None

        subscription.plan_id = plan_id

        self.db.commit()
        self.db.refresh(subscription)

        return subscription