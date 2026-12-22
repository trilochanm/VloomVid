"""Live PostgreSQL runtime verification for Track A, C1, C2-B, C2-C1, and C2-C2.

Skipped automatically unless ``PRISMXP_TEST_POSTGRES_URL`` is set in the
environment, so default SQLite test runs remain isolated and fast.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import os
import threading
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.orm import sessionmaker

from backend.api.auth_routes import _welcome_bonus_entry_id
from backend.auth.password import hash_password
from backend.database.models import (
    CreditLedgerEntryDB,
    ModelPricingDB,
    PlanDB,
    PlanPriceDB,
    UserCreditAccountDB,
    UserDB,
    UserSubscriptionDB,
    VideoJobDB,
)
from backend.database.repository import CreditRepository, VideoJobRepository
from backend.database.user_repository import UserRepository
from backend.services.account_deletion_service import AccountDeletionService
from backend.services.credit_service import CreditService
from backend.services.subscription_service import (
    MICROCREDITS_PER_CREDIT,
    SUBSCRIPTION_EXPIRY_ENTRY_TYPE,
    SUBSCRIPTION_RELEASE_ENTRY_TYPE,
    SubscriptionService,
)
from backend.services.video_creation_service import VideoCreationService


PG_URL = os.environ.get("PRISMXP_TEST_POSTGRES_URL", "").strip()
pytestmark = pytest.mark.skipif(
    not PG_URL or not PG_URL.startswith("postgresql"),
    reason="PRISMXP_TEST_POSTGRES_URL is not set; skipping live PostgreSQL tests.",
)

WAN_MODEL = "fal-ai/wan-25-preview/text-to-video"
WAN_RATES = {"480p": 50000, "720p": 100000, "1080p": 150000}


@pytest.fixture(scope="module")
def pg_session_factory():
    engine = create_engine(PG_URL, future=True, pool_size=12, max_overflow=12)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    try:
        yield factory
    finally:
        engine.dispose()


def _ensure_wan_pricing(db) -> None:
    existing = db.scalar(
        select(ModelPricingDB).where(
            ModelPricingDB.provider == "fal",
            ModelPricingDB.model == WAN_MODEL,
            ModelPricingDB.generation_mode == "text-to-video",
            ModelPricingDB.is_active.is_(True),
        )
    )
    if existing is None:
        db.add(
            ModelPricingDB(
                id=f"wan-pg-{uuid4().hex[:10]}",
                provider="fal",
                model=WAN_MODEL,
                input_type="text",
                output_type="video",
                billing_unit="second",
                billing_quantity=1,
                price_usd_micros=50000,
                generation_mode="text-to-video",
                source="PG live verification fixture",
                pricing_parameters={"rates": WAN_RATES},
                is_active=True,
            )
        )


def _ensure_creator_plan(db) -> None:
    if db.get(PlanDB, "creator") is None:
        db.add(
            PlanDB(
                id="creator",
                name="Creator",
                monthly_credits=2000,
                price_cents=1099,
                is_active=True,
            )
        )
    if db.get(PlanPriceDB, "creator:monthly:v1") is None:
        db.add(
            PlanPriceDB(
                id="creator:monthly:v1",
                plan_id="creator",
                billing_interval="monthly",
                amount_cents=1099,
                currency="USD",
                monthly_credit_release=1099,
                is_active=True,
                version=1,
            )
        )


def test_pg_c1_claim_next_queued_job_skip_locked(pg_session_factory):
    """4 concurrent PostgreSQL workers claiming 4 queued jobs via FOR UPDATE SKIP LOCKED
    must each claim a distinct job with zero duplicates."""
    prefix = f"pg-c1-{uuid4().hex[:8]}"
    user_id = f"user-{prefix}"
    job_ids = [f"{prefix}-job-{i}" for i in range(4)]

    seed_db = pg_session_factory()
    try:
        repo = VideoJobRepository(seed_db)
        for jid in job_ids:
            repo.create(
                job_id=jid,
                user_id=user_id,
                prompt="PG skip locked test",
                provider="mock",
                model="mock-model",
                duration_seconds=5,
                status="queued",
            )
        seed_db.commit()
    finally:
        seed_db.close()

    barrier = threading.Barrier(4)
    claimed: list[str] = []
    errors: list[Exception] = []

    def worker():
        db = pg_session_factory()
        try:
            repo = VideoJobRepository(db)
            barrier.wait(timeout=10)
            job = repo.claim_next_queued_job()
            if job is not None:
                claimed.append(job.id)
        except Exception as exc:
            db.rollback()
            errors.append(exc)
        finally:
            db.close()

    threads = [threading.Thread(target=worker) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert errors == []
    assert len(claimed) == 4
    assert len(set(claimed)) == 4


def test_pg_c2b_concurrent_create_account_and_atomic_grants(pg_session_factory):
    """6 concurrent PostgreSQL connections creating the same account and granting
    credits must recover from UniqueViolation via SAVEPOINT without aborting outer tx."""
    user_id = f"pg-c2b-{uuid4().hex[:10]}"
    worker_count = 6
    grant_amount = 250
    barrier = threading.Barrier(worker_count)
    errors: list[Exception] = []

    def worker(idx: int):
        db = pg_session_factory()
        try:
            repo = CreditRepository(db)
            barrier.wait(timeout=10)
            repo.add_credits(
                user_id=user_id,
                amount_microcredits=grant_amount,
                entry_type="grant",
                reference_id=f"pg-grant-{idx}",
            )
            db.commit()
        except Exception as exc:
            db.rollback()
            errors.append(exc)
        finally:
            db.close()

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(worker_count)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert errors == []

    verify_db = pg_session_factory()
    try:
        repo = CreditRepository(verify_db)
        assert repo.get_balance(user_id) == worker_count * grant_amount
        ledger = repo.get_ledger(user_id)
        assert len(ledger) == worker_count
        assert sum(e.amount_microcredits for e in ledger) == worker_count * grant_amount
    finally:
        verify_db.close()


def test_pg_c2b_and_h1_concurrent_duplicate_entry_id_and_conflict(pg_session_factory):
    """6 concurrent PostgreSQL connections using the same deterministic welcome-bonus
    UUID5 entry_id must increment once; a conflicting reuse must raise ValueError
    while keeping the outer PostgreSQL transaction usable."""
    user_id = f"pg-h1-{uuid4().hex[:10]}"
    entry_id = _welcome_bonus_entry_id(user_id)
    worker_count = 6
    barrier = threading.Barrier(worker_count)
    returned_ids: list[str] = []
    errors: list[Exception] = []

    def worker():
        db = pg_session_factory()
        try:
            repo = CreditRepository(db)
            barrier.wait(timeout=10)
            entry = repo.add_credits(
                user_id=user_id,
                amount_microcredits=10_000,
                entry_type="welcome_bonus",
                reference_id=f"welcome_{user_id}",
                description="Welcome bonus credits",
                entry_id=entry_id,
            )
            db.commit()
            returned_ids.append(entry.id)
        except Exception as exc:
            db.rollback()
            errors.append(exc)
        finally:
            db.close()

    threads = [threading.Thread(target=worker) for _ in range(worker_count)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert errors == []
    assert returned_ids == [entry_id] * worker_count

    verify_db = pg_session_factory()
    try:
        repo = CreditRepository(verify_db)
        assert repo.get_balance(user_id) == 10_000
        assert len(repo.get_ledger(user_id)) == 1

        # Conflicting duplicate must raise ValueError and leave PG outer tx usable
        with pytest.raises(ValueError, match="Conflicting credit ledger entry"):
            repo.add_credits(
                user_id=user_id,
                amount_microcredits=99_999,
                entry_type="welcome_bonus",
                reference_id=f"welcome_{user_id}",
                entry_id=entry_id,
            )
        assert verify_db.execute(text("SELECT 1")).scalar_one() == 1
        assert repo.get_balance(user_id) == 10_000
    finally:
        verify_db.close()


def test_pg_c2c1_m3_concurrent_video_idempotency_for_update(pg_session_factory):
    """Two concurrent PostgreSQL requests with the same idempotency_key on a Creator
    plan (limit=2) serialize on SELECT ... FOR UPDATE and charge credits once."""
    user_id = f"pg-m3-{uuid4().hex[:10]}"
    idempotency_key = f"pg-idem-{uuid4().hex}"
    initial_balance = 100_000
    now = datetime.now(timezone.utc)

    seed_db = pg_session_factory()
    try:
        _ensure_wan_pricing(seed_db)
        _ensure_creator_plan(seed_db)
        seed_db.add(
            UserSubscriptionDB(
                id=f"sub-{uuid4().hex[:10]}",
                user_id=user_id,
                plan_id="creator",
                status="active",
                started_at=now - timedelta(days=1),
                current_period_start=now - timedelta(days=1),
                current_period_end=now + timedelta(days=29),
            )
        )
        CreditRepository(seed_db).add_credits(
            user_id=user_id,
            amount_microcredits=initial_balance,
            entry_type="grant",
            reference_id="pg-m3-seed",
        )
        seed_db.commit()
    finally:
        seed_db.close()

    barrier = threading.Barrier(2)
    results: list[tuple[str, int]] = []
    errors: list[Exception] = []

    def worker():
        db = pg_session_factory()
        try:
            svc = VideoCreationService(db)
            real_lookup = svc.job_manager.get_job_by_idempotency_key
            first = {"done": False}

            def sync_lookup(*args, **kwargs):
                found = real_lookup(*args, **kwargs)
                if not first["done"]:
                    first["done"] = True
                    barrier.wait(timeout=10)
                return found

            svc.job_manager.get_job_by_idempotency_key = sync_lookup
            job, _, charged = svc.create_video_job(
                user_id=user_id,
                prompt="PG concurrent idempotency test",
                provider="fal",
                model=WAN_MODEL,
                duration_seconds=5,
                generation_mode="text-to-video",
                generation_settings={"resolution": "480p", "aspect_ratio": "16:9"},
                idempotency_key=idempotency_key,
            )
            db.commit()
            results.append((job.id, charged))
        except Exception as exc:
            db.rollback()
            errors.append(exc)
        finally:
            db.close()

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert errors == []
    assert len(results) == 2
    assert results[0][0] == results[1][0]
    assert results[0][1] == results[1][1]

    verify_db = pg_session_factory()
    try:
        job_count = verify_db.scalar(
            select(func.count())
            .select_from(VideoJobDB)
            .where(VideoJobDB.user_id == user_id)
        )
        assert job_count == 1
        repo = CreditRepository(verify_db)
        assert repo.get_balance(user_id) == initial_balance - results[0][1]
    finally:
        verify_db.close()


def test_pg_c2c1_h2_concurrent_renewal_and_video_deduction_for_update(pg_session_factory):
    """Overlapping cycle-1 renewal and video deduction on PostgreSQL serialize
    on SELECT ... FOR UPDATE with exact balance == ledger sum."""
    user_id = f"pg-h2-{uuid4().hex[:10]}"
    sub_id = f"sub-pg-h2-{uuid4().hex[:10]}"
    monthly_microcredits = 1099 * MICROCREDITS_PER_CREDIT
    now = datetime.now(timezone.utc)

    seed_db = pg_session_factory()
    try:
        _ensure_wan_pricing(seed_db)
        _ensure_creator_plan(seed_db)
        seed_db.add(
            UserSubscriptionDB(
                id=sub_id,
                user_id=user_id,
                plan_id="creator",
                status="active",
                started_at=now - timedelta(days=35),
                current_period_start=now - timedelta(days=35),
                current_period_end=now + timedelta(days=330),
            )
        )
        CreditRepository(seed_db).add_credits(
            user_id=user_id,
            amount_microcredits=monthly_microcredits,
            entry_type=SUBSCRIPTION_RELEASE_ENTRY_TYPE,
            reference_id=sub_id,
            description="Creator monthly credits",
        )
        seed_db.commit()
    finally:
        seed_db.close()

    barrier = threading.Barrier(2)
    errors: list[Exception] = []

    def renew():
        db = pg_session_factory()
        try:
            svc = SubscriptionService(db)
            real_lock = svc._lock_credit_account

            def sync_lock(uid: str):
                barrier.wait(timeout=10)
                real_lock(uid)

            svc._lock_credit_account = sync_lock
            entry = svc.release_monthly_credits(sub_id, now=now)
            assert entry is not None
        except Exception as exc:
            db.rollback()
            errors.append(exc)
        finally:
            db.close()

    def deduct():
        db = pg_session_factory()
        try:
            svc = VideoCreationService(db)
            real_create = svc.credit_service.repository.create_account

            def sync_create(uid: str):
                acc = real_create(uid)
                barrier.wait(timeout=10)
                return acc

            svc.credit_service.repository.create_account = sync_create
            svc.create_video_job(
                user_id=user_id,
                prompt="PG H2 concurrent video",
                provider="fal",
                model=WAN_MODEL,
                duration_seconds=5,
                generation_mode="text-to-video",
                generation_settings={"resolution": "480p", "aspect_ratio": "16:9"},
            )
            db.commit()
        except Exception as exc:
            db.rollback()
            errors.append(exc)
        finally:
            db.close()

    t1 = threading.Thread(target=renew)
    t2 = threading.Thread(target=deduct)
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    assert errors == []

    verify_db = pg_session_factory()
    try:
        repo = CreditRepository(verify_db)
        ledger = repo.get_ledger(user_id)
        assert repo.get_balance(user_id) == sum(e.amount_microcredits for e in ledger)
        assert len([e for e in ledger if e.entry_type == SUBSCRIPTION_EXPIRY_ENTRY_TYPE]) == 1
        assert len([e for e in ledger if e.entry_type == "generation"]) == 1
    finally:
        verify_db.close()


def test_pg_c2c2_h4_real_server_sql_error_recovers_via_savepoint(
    pg_session_factory, monkeypatch: pytest.MonkeyPatch
):
    """Trigger a genuine PostgreSQL server-side SQL error (SELECT 1/0 ->
    DivisionByZero) inside refund_failed_generation() during delete_account().
    Without SAVEPOINT, PostgreSQL would enter InFailedSqlTransaction and crash
    Step 4; with _safe_refund_job()'s SAVEPOINT, delete_account() commits cleanly."""
    user_id = f"pg-h4-{uuid4().hex[:10]}"
    raw_password = "PgDelete123!"
    job_id = f"pg-h4-job-{uuid4().hex[:8]}"

    db = pg_session_factory()
    try:
        user = UserRepository(db).create(
            user_id=user_id,
            email=f"{user_id}@example.com",
            password_hash=hash_password(raw_password),
            is_active=True,
        )
        cs = CreditService(db)
        cs.grant_credits(user_id=user_id, amount_microcredits=10_000, entry_type="welcome_bonus")
        VideoJobRepository(db).create(
            job_id=job_id,
            user_id=user_id,
            prompt="PG H4 real SQL error test",
            provider="mock",
            model="mock-model",
            duration_seconds=5,
            status="queued",
        )
        cs.charge_credits(user_id=user_id, amount_microcredits=2_500, reference_id=job_id)
        db.commit()

        service = AccountDeletionService(db)

        def server_sql_error_refund(job_id: str):
            # Genuine PostgreSQL server-side DivisionByZero error!
            db.execute(text("SELECT 1 / 0"))

        monkeypatch.setattr(
            service.credit_service, "refund_failed_generation", server_sql_error_refund
        )

        # Must recover from SAVEPOINT without InFailedSqlTransaction and commit deletion
        service.delete_account(user=user, password=raw_password)
    finally:
        db.close()

    verify_db = pg_session_factory()
    try:
        deleted = verify_db.get(UserDB, user_id)
        assert deleted is not None
        assert deleted.is_active is False
        assert deleted.email == f"deleted_{user_id}@deleted.local"
        acc = verify_db.get(UserCreditAccountDB, user_id)
        assert acc is not None
        assert acc.balance_microcredits == 0
    finally:
        verify_db.close()


def test_pg_razorpay_concurrent_verify_and_webhook_fulfill_once(pg_session_factory):
    """Concurrent checkout verify + webhook fulfillment of the same paid order on
    PostgreSQL must activate exactly one subscription and release credits once."""
    from backend.database.models import PaymentOrderDB
    from backend.services.razorpay_service import RazorpayBillingService

    user_id = f"pg-rzp-{uuid4().hex[:10]}"
    now = datetime.now(timezone.utc)
    order_id = str(uuid4())

    seed_db = pg_session_factory()
    try:
        _ensure_creator_plan(seed_db)
        seed_db.add(
            UserDB(
                id=user_id,
                email=f"{user_id}@example.com",
                password_hash=hash_password("PgRzp123!"),
                is_active=True,
            )
        )
        seed_db.flush()
        seed_db.add(
            PaymentOrderDB(
                id=order_id,
                user_id=user_id,
                plan_id="creator",
                plan_price_id="creator:monthly:v1",
                billing_interval="monthly",
                provider="razorpay",
                provider_order_id=f"order_{uuid4().hex[:14]}",
                amount_cents=1099,
                currency="USD",
                status="created",
            )
        )
        seed_db.commit()
    finally:
        seed_db.close()

    barrier = threading.Barrier(2)
    errors: list[Exception] = []

    def fulfill(pay_suffix: str):
        db = pg_session_factory()
        try:
            svc = RazorpayBillingService(db)
            barrier.wait(timeout=10)
            svc._fulfill_paid_order(
                order_id=order_id,
                provider_payment_id=f"pay_{pay_suffix}",
                provider_signature=None,
            )
        except Exception as exc:
            db.rollback()
            errors.append(exc)
        finally:
            db.close()

    threads = [threading.Thread(target=fulfill, args=(s,)) for s in ("a", "a")]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert errors == []

    verify_db = pg_session_factory()
    try:
        repo = CreditRepository(verify_db)
        assert repo.get_balance(user_id) == 1099 * MICROCREDITS_PER_CREDIT
        active = verify_db.scalar(
            select(func.count())
            .select_from(UserSubscriptionDB)
            .where(
                UserSubscriptionDB.user_id == user_id,
                UserSubscriptionDB.status == "active",
            )
        )
        assert active == 1
        assert len(repo.get_ledger(user_id)) == 1
    finally:
        verify_db.close()


def test_pg_concurrent_period_end_expiry_and_refund_clawback_preserve_bonus(
    pg_session_factory,
):
    """Concurrent period-end subscription expiry and Razorpay refund clawback on
    PostgreSQL must serialize on SELECT ... FOR UPDATE and never double-deduct
    into the user's welcome bonus."""
    from backend.database.models import PaymentOrderDB
    from backend.services.razorpay_service import RazorpayBillingService

    user_id = f"pg-exp-rfnd-{uuid4().hex[:10]}"
    order_id = str(uuid4())
    now = datetime.now(timezone.utc)

    seed_db = pg_session_factory()
    try:
        _ensure_creator_plan(seed_db)
        seed_db.add(
            UserDB(
                id=user_id,
                email=f"{user_id}@example.com",
                password_hash=hash_password("PgExpRfnd123!"),
                is_active=True,
            )
        )
        seed_db.flush()
        CreditRepository(seed_db).add_credits(
            user_id=user_id,
            amount_microcredits=10_000,
            entry_type="welcome_bonus",
            reference_id=f"welcome:{user_id}",
            description="Welcome bonus",
        )
        seed_db.add(
            PaymentOrderDB(
                id=order_id,
                user_id=user_id,
                plan_id="creator",
                plan_price_id="creator:monthly:v1",
                billing_interval="monthly",
                provider="razorpay",
                provider_order_id=f"order_{uuid4().hex[:14]}",
                amount_cents=1099,
                currency="USD",
                status="created",
            )
        )
        seed_db.commit()

        sub = RazorpayBillingService(seed_db)._fulfill_paid_order(
            order_id=order_id,
            provider_payment_id=f"pay_{uuid4().hex[:12]}",
            provider_signature=None,
        )
        sub_id = sub.id
        sub.current_period_end = now - timedelta(minutes=1)
        seed_db.commit()
    finally:
        seed_db.close()

    barrier = threading.Barrier(2)
    errors: list[Exception] = []

    def run_expiry():
        db = pg_session_factory()
        try:
            barrier.wait(timeout=10)
            SubscriptionService(db).expire_ended_subscription(sub_id, now=now)
        except Exception as exc:
            db.rollback()
            errors.append(exc)
        finally:
            db.close()

    def run_refund():
        db = pg_session_factory()
        try:
            barrier.wait(timeout=10)
            RazorpayBillingService(db)._handle_order_refund_or_dispute(
                order_id=order_id,
                event_type="refund.processed",
            )
        except Exception as exc:
            db.rollback()
            errors.append(exc)
        finally:
            db.close()

    t1 = threading.Thread(target=run_expiry)
    t2 = threading.Thread(target=run_refund)
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    assert errors == []

    verify_db = pg_session_factory()
    try:
        repo = CreditRepository(verify_db)
        assert repo.get_balance(user_id) == 10_000
        ledger_sum = sum(e.amount_microcredits for e in repo.get_ledger(user_id))
        assert ledger_sum == 10_000
        order_row = verify_db.get(PaymentOrderDB, order_id)
        assert order_row is not None and order_row.status == "refunded"
    finally:
        verify_db.close()


def test_pg_admin_plan_price_version_rotation_partial_unique_index(
    pg_session_factory,
):
    """Rotating active monthly & annual PlanPriceDB versions on live PostgreSQL
    must satisfy the partial unique index uq_plan_prices_active_interval."""
    from backend.api.admin_billing_routes import _rotate_interval_price

    plan_id = f"pg-studio-{uuid4().hex[:8]}"
    now = datetime.now(timezone.utc)

    db = pg_session_factory()
    try:
        db.add(
            PlanDB(
                id=plan_id,
                name=f"PG Studio {plan_id}",
                monthly_credits=2000,
                price_cents=1999,
                is_active=True,
                created_at=now,
            )
        )
        db.flush()

        v1 = _rotate_interval_price(
            db,
            plan_id=plan_id,
            billing_interval="monthly",
            amount_cents=1999,
            currency="USD",
            monthly_credit_release=2000,
            now=now,
        )
        db.commit()
        assert v1.version == 1 and v1.is_active is True

        v2 = _rotate_interval_price(
            db,
            plan_id=plan_id,
            billing_interval="monthly",
            amount_cents=2499,
            currency="USD",
            monthly_credit_release=2500,
            now=now + timedelta(seconds=5),
        )
        db.commit()
        db.refresh(v1)
        assert v1.is_active is False
        assert v2.version == 2 and v2.is_active is True
    finally:
        db.close()
