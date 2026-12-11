import calendar
from datetime import datetime, timedelta, timezone
from uuid import NAMESPACE_URL, uuid4, uuid5

from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.database.models import (
    CreditLedgerEntryDB,
    PlanDB,
    PlanPriceDB,
    UserCreditAccountDB,
    UserSubscriptionDB,
)
from backend.database.repository import (
    CreditRepository,
    PlanRepository,
    SubscriptionRepository,
)


MICROCREDITS_PER_CREDIT = 100
SUBSCRIPTION_RELEASE_ENTRY_TYPE = "subscription"
SUBSCRIPTION_EXPIRY_ENTRY_TYPE = "subscription_expiry"


class PaidSubscriptionCheckoutUnavailableError(ValueError):
    """Raised when a paid plan is requested without an available checkout."""


def resolve_monthly_credit_release(
    plan: PlanDB,
    prices: list[PlanPriceDB],
) -> int:
    """
    Credits released each month for a plan, independent of billing interval.

    Monthly and annual subscribers receive the same monthly allocation, so the
    active monthly price row is authoritative. Plans without interval prices
    (e.g. Free) keep their existing plan.monthly_credits entitlement.
    """
    for price in prices:
        if price.is_active and price.billing_interval == "monthly":
            return price.monthly_credit_release
    return plan.monthly_credits


def _as_utc(value: datetime) -> datetime:
    # SQLite returns naive datetimes for timezone-aware columns.
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _add_months(value: datetime, months: int) -> datetime:
    month_index = value.month - 1 + months
    year = value.year + month_index // 12
    month = month_index % 12 + 1
    day = min(value.day, calendar.monthrange(year, month)[1])
    return value.replace(year=year, month=month, day=day)


def release_cycle_index(started_at: datetime, now: datetime) -> int:
    """
    Zero-based monthly cycle containing ``now``; -1 if before ``started_at``.
    Cycle N begins N calendar months after the subscription start.
    """
    start = _as_utc(started_at)
    now = _as_utc(now)
    if now < start:
        return -1
    months = (now.year - start.year) * 12 + (now.month - start.month)
    if _add_months(start, months) > now:
        months -= 1
    return months


def _release_reference_id(subscription_id: str, cycle: int) -> str:
    # Cycle 0 keeps the historical reference (the subscription id) so grants
    # recorded before monthly releases existed are recognised as released.
    if cycle == 0:
        return subscription_id
    return f"{subscription_id}:{cycle}"


def _release_entry_id(subscription_id: str, cycle: int) -> str:
    return str(
        uuid5(
            NAMESPACE_URL,
            f"subscription-credit-release:{subscription_id}:{cycle}",
        )
    )


def _expiry_entry_id(subscription_id: str, cycle: int) -> str:
    return str(
        uuid5(
            NAMESPACE_URL,
            f"subscription-credit-expiry:{subscription_id}:{cycle}",
        )
    )


def resolve_plan_concurrency_limit(plan: PlanDB | None) -> int:
    """
    Derives maximum simultaneous active video jobs from plan metadata.
    Reuses existing plan fields (monthly_credits, name, id) without assuming a schema column.

    Mapping:
    - Free / No plan: 1 simultaneous active job
    - Starter (monthly_credits < 2000): 1 simultaneous active job
    - Creator / Plus (monthly_credits >= 2000 or 'creator'/'plus' in name): 2 simultaneous active jobs
    - Pro / Team (monthly_credits >= 5000 or 'pro' in name): 3 simultaneous active jobs
    - Enterprise / Custom (monthly_credits >= 10000 or 'enterprise' in name): 5 simultaneous active jobs
    """
    if plan is None:
        return 1

    name = (plan.name or "").lower()
    plan_id = (plan.id or "").lower()

    if "enterprise" in name or "enterprise" in plan_id or plan.monthly_credits >= 10000:
        return 5
    if "pro" in name or "pro" in plan_id or plan.monthly_credits >= 5000:
        return 3
    if "creator" in name or "plus" in name or "creator" in plan_id or plan.monthly_credits >= 2000:
        return 2
    return 1



class SubscriptionService:
    """
    Business logic for user subscriptions.

    SubscriptionService coordinates:
        PlanRepository
        SubscriptionRepository
        CreditRepository
    """

    def __init__(self, db: Session):

        self.db = db

        self.plan_repository = PlanRepository(db)
        self.subscription_repository = (
            SubscriptionRepository(db)
        )
        self.credit_repository = (
            CreditRepository(db)
        )

    # ---------------------------------------------------------
    # CREATE SUBSCRIPTION
    # ---------------------------------------------------------

    def create_subscription(
        self,
        user_id: str,
        plan_id: str,
    ):

        try:

            # ---------------------------------
            # FIND PLAN
            # ---------------------------------

            plan = self.plan_repository.get_by_id(
                plan_id
            )

            if plan is None:
                raise ValueError(
                    f"Plan not found: {plan_id}"
                )

            if not plan.is_active:
                raise ValueError(
                    f"Plan is inactive: {plan_id}"
                )

            if plan.id != "free" or plan.price_cents != 0:
                raise PaidSubscriptionCheckoutUnavailableError(
                    "Paid checkout is temporarily unavailable. Please try again later."
                )

            # ---------------------------------
            # CHECK EXISTING SUBSCRIPTION
            # ---------------------------------

            existing = (
                self.subscription_repository
                .get_active_for_user(user_id)
            )

            if existing is not None:
                raise ValueError(
                    "User already has an active subscription."
                )

            # ---------------------------------
            # CREATE PERIOD
            # ---------------------------------

            now = datetime.now(timezone.utc)

            period_end = now + timedelta(days=30)

            subscription_id = str(uuid4())

            # ---------------------------------
            # CREATE SUBSCRIPTION
            # ---------------------------------

            subscription = (
                self.subscription_repository.create(
                    subscription_id=subscription_id,
                    user_id=user_id,
                    plan_id=plan_id,
                    started_at=now,
                    current_period_start=now,
                    current_period_end=period_end,
                )
            )

            # ---------------------------------
            # CREATE CREDIT ACCOUNT
            # ---------------------------------

            self.credit_repository.create_account(
                user_id
            )

            # ---------------------------------
            # GRANT FIRST MONTH'S CREDITS
            # ---------------------------------

            self._release_cycle(
                subscription,
                plan,
                cycle=0,
            )

            # ---------------------------------
            # COMMIT EVERYTHING TOGETHER
            # ---------------------------------

            self.db.commit()

            self.db.refresh(subscription)

            return subscription

        except Exception:
            self.db.rollback()
            raise

    # ---------------------------------------------------------
    # MONTHLY CREDIT RELEASE
    # ---------------------------------------------------------

    def release_monthly_credits(
        self,
        subscription_id: str,
        *,
        now: datetime | None = None,
    ) -> CreditLedgerEntryDB | None:
        """
        Release the current month's credits for a subscription.

        - Same monthly amount for monthly and annual billing.
        - Annual periods are released one month at a time, never upfront.
        - Unused credits from the previous release expire (no rollover).
        - Safe to call repeatedly: each monthly cycle is released once.

        Returns the release ledger entry for the current cycle, or None when
        nothing is due (inactive subscription or period ended).
        """
        now = _as_utc(now or datetime.now(timezone.utc))

        subscription = self.subscription_repository.get_by_id(
            subscription_id
        )
        if subscription is None:
            raise ValueError(
                f"Subscription not found: {subscription_id}"
            )

        if subscription.status != "active":
            return None

        if now >= _as_utc(subscription.current_period_end):
            return None

        cycle = release_cycle_index(subscription.started_at, now)
        if cycle < 0:
            return None

        plan = self.plan_repository.get_by_id(subscription.plan_id)
        if plan is None:
            raise ValueError(
                f"Plan not found: {subscription.plan_id}"
            )

        try:
            entry = self._release_cycle(subscription, plan, cycle=cycle)
            self.db.commit()
            return entry
        except Exception:
            self.db.rollback()
            raise

    def _find_release(
        self,
        subscription: UserSubscriptionDB,
        cycle: int,
    ) -> CreditLedgerEntryDB | None:
        existing = self.db.get(
            CreditLedgerEntryDB,
            _release_entry_id(subscription.id, cycle),
        )
        if existing is not None:
            return existing

        return self.db.scalars(
            select(CreditLedgerEntryDB).where(
                CreditLedgerEntryDB.user_id == subscription.user_id,
                CreditLedgerEntryDB.entry_type
                == SUBSCRIPTION_RELEASE_ENTRY_TYPE,
                CreditLedgerEntryDB.reference_id
                == _release_reference_id(subscription.id, cycle),
            )
        ).first()

    def _ensure_sqlite_outer_transaction(self) -> None:
        """Ensure SQLite has an active outer BEGIN before SAVEPOINT."""
        conn = self.db.connection()
        if conn.dialect.name != "sqlite":
            return
        driver_conn = getattr(conn.connection, "driver_connection", None)
        if driver_conn is not None and not getattr(driver_conn, "in_transaction", True):
            conn.exec_driver_sql("BEGIN")

    def _lock_credit_account(self, user_id: str) -> None:
        """Acquire the per-user credit account lock (matches VideoCreationService)."""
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
                .execution_options(synchronize_session=False)
            )
        else:
            self.db.execute(
                select(UserCreditAccountDB.user_id)
                .where(UserCreditAccountDB.user_id == user_id)
                .with_for_update()
            ).scalar_one_or_none()

    def _release_cycle(
        self,
        subscription: UserSubscriptionDB,
        plan: PlanDB,
        *,
        cycle: int,
    ) -> CreditLedgerEntryDB | None:
        existing = self._find_release(subscription, cycle)
        if existing is not None:
            return existing

        monthly_credits = resolve_monthly_credit_release(
            plan,
            self.plan_repository.get_prices_for_plan(plan.id),
        )
        amount_microcredits = monthly_credits * MICROCREDITS_PER_CREDIT
        if amount_microcredits <= 0:
            return None

        # Ensure the account exists and lock it before re-checking release state
        # and computing unused credits to expire.
        self.credit_repository.create_account(subscription.user_id)
        self._lock_credit_account(subscription.user_id)

        existing = self._find_release(subscription, cycle)
        if existing is not None:
            return existing

        try:
            self._ensure_sqlite_outer_transaction()
            with self.db.begin_nested():
                if cycle > 0:
                    self._expire_unused_credits(subscription, cycle)

                return self.credit_repository.add_credits(
                    user_id=subscription.user_id,
                    amount_microcredits=amount_microcredits,
                    entry_type=SUBSCRIPTION_RELEASE_ENTRY_TYPE,
                    reference_id=_release_reference_id(
                        subscription.id, cycle
                    ),
                    description=f"{plan.name} monthly credits",
                    entry_id=_release_entry_id(subscription.id, cycle),
                )
        except IntegrityError:
            # A concurrent run released this cycle first.
            existing = self._find_release(subscription, cycle)
            if existing is None:
                raise
            return existing

    def _expire_unused_credits(
        self,
        subscription: UserSubscriptionDB,
        cycle: int,
    ) -> None:
        """
        Expire whatever remains of the previous monthly release so unused
        subscription credits never roll over into the next month.
        """
        previous = self.db.scalars(
            select(CreditLedgerEntryDB)
            .where(
                CreditLedgerEntryDB.user_id == subscription.user_id,
                CreditLedgerEntryDB.entry_type
                == SUBSCRIPTION_RELEASE_ENTRY_TYPE,
                or_(
                    CreditLedgerEntryDB.reference_id == subscription.id,
                    CreditLedgerEntryDB.reference_id.startswith(
                        f"{subscription.id}:",
                        autoescape=True,
                    ),
                ),
            )
            .order_by(CreditLedgerEntryDB.created_at.desc())
        ).first()
        if previous is None:
            return

        # Read the latest balance directly from the database while holding the
        # per-user account lock to avoid stale ORM identity-map values.
        balance = (
            self.db.scalar(
                select(UserCreditAccountDB.balance_microcredits).where(
                    UserCreditAccountDB.user_id == subscription.user_id
                )
            )
            or 0
        )
        # Deduct net usage (generation charges minus refunds) since the previous
        # subscription release so non-expiring bonus/welcome credits are preserved
        # even when deductions occur before renewal expiry.
        net_usage_delta = (
            self.db.scalar(
                select(
                    func.coalesce(
                        func.sum(CreditLedgerEntryDB.amount_microcredits),
                        0,
                    )
                ).where(
                    CreditLedgerEntryDB.user_id == subscription.user_id,
                    CreditLedgerEntryDB.entry_type.in_(("generation", "refund")),
                    CreditLedgerEntryDB.created_at >= previous.created_at,
                    CreditLedgerEntryDB.id != previous.id,
                )
            )
            or 0
        )
        net_spent_since_previous = max(0, -int(net_usage_delta))
        remaining_subscription = max(
            0, previous.amount_microcredits - net_spent_since_previous
        )
        unused = min(balance, remaining_subscription)
        if unused <= 0:
            return

        self.credit_repository.deduct_credits(
            user_id=subscription.user_id,
            amount_microcredits=unused,
            entry_type=SUBSCRIPTION_EXPIRY_ENTRY_TYPE,
            reference_id=previous.reference_id,
            description="Unused monthly subscription credits expired",
            entry_id=_expiry_entry_id(subscription.id, cycle),
        )


    # ---------------------------------------------------------
    # GET ACTIVE SUBSCRIPTION
    # ---------------------------------------------------------

    def get_active_subscription(
        self,
        user_id: str,
    ):

        return (
            self.subscription_repository
            .get_active_for_user(user_id)
        )

    # ---------------------------------------------------------
    # CANCEL
    # ---------------------------------------------------------

    def cancel_subscription(
        self,
        subscription_id: str,
    ):

        subscription = (
            self.subscription_repository
            .get_by_id(subscription_id)
        )

        if subscription is None:
            raise ValueError(
                f"Subscription not found: "
                f"{subscription_id}"
            )

        if subscription.status != "active":
            raise ValueError(
                "Subscription is not active."
            )

        return self.subscription_repository.cancel(
            subscription_id=subscription_id,
            cancelled_at=datetime.now(timezone.utc),
        )

    # ---------------------------------------------------------
    # CONCURRENCY LIMIT
    # ---------------------------------------------------------

    def get_user_concurrency_limit(
        self,
        user_id: str,
    ) -> int:
        """
        Return the maximum number of simultaneous active video generation jobs
        permitted for the given user, based on their active subscription plan.
        """
        active_sub = self.get_active_subscription(user_id)
        if active_sub is None:
            return resolve_plan_concurrency_limit(None)

        plan = self.plan_repository.get_by_id(active_sub.plan_id)
        return resolve_plan_concurrency_limit(plan)

