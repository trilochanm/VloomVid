"""Isolated concurrency regression tests for PRISMXP Track C2-C1 (M3 + H2).

All tests execute strictly against disposable SQLite databases created under
pytest ``tmp_path``. No test connects to or mutates any project database.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
import sqlite3
import threading
from uuid import uuid4

from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import sessionmaker

from backend.database.connection import Base
from backend.database.models import (
    CreditLedgerEntryDB,
    ModelPricingDB,
    PlanDB,
    PlanPriceDB,
    UserSubscriptionDB,
    VideoJobDB,
)
from backend.database.repository import CreditRepository
from backend.services.subscription_service import (
    MICROCREDITS_PER_CREDIT,
    SUBSCRIPTION_EXPIRY_ENTRY_TYPE,
    SUBSCRIPTION_RELEASE_ENTRY_TYPE,
    SubscriptionService,
)
from backend.services.video_creation_service import VideoCreationService


WAN_MODEL = "fal-ai/wan-25-preview/text-to-video"
WAN_RATES = {"480p": 50000, "720p": 100000, "1080p": 150000}


def _build_concurrent_sqlite_factory(tmp_path: Path, name: str = "track_c2c1.db"):
    db_path = (tmp_path / name).resolve()
    engine = create_engine(
        f"sqlite:///{db_path.as_posix()}",
        future=True,
        connect_args={"check_same_thread": False, "timeout": 30.0},
    )

    @event.listens_for(engine, "connect")
    def _configure_sqlite(dbapi_conn, _conn_record):
        if isinstance(dbapi_conn, sqlite3.Connection):
            cursor = dbapi_conn.cursor()
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA busy_timeout=30000")
            cursor.close()

    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    return factory, engine


def _seed_wan_pricing(db) -> None:
    db.add(
        ModelPricingDB(
            id=f"wan-pricing-{uuid4().hex}",
            provider="fal",
            model=WAN_MODEL,
            input_type="text",
            output_type="video",
            billing_unit="second",
            billing_quantity=1,
            price_usd_micros=50000,
            generation_mode="text-to-video",
            source="C2-C1 isolated test fixture",
            pricing_parameters={"rates": WAN_RATES},
            is_active=True,
        )
    )


def _seed_plan_and_subscription(
    db,
    *,
    user_id: str,
    plan_id: str,
    plan_name: str,
    monthly_credits: int,
    price_cents: int,
    started_at: datetime,
    period_end: datetime,
    monthly_price_release: int | None = None,
) -> str:
    plan = PlanDB(
        id=plan_id,
        name=plan_name,
        monthly_credits=monthly_credits,
        price_cents=price_cents,
        is_active=True,
    )
    db.add(plan)
    if monthly_price_release is not None:
        db.add(
            PlanPriceDB(
                id=f"{plan_id}:monthly:v1",
                plan_id=plan_id,
                billing_interval="monthly",
                amount_cents=price_cents,
                currency="USD",
                monthly_credit_release=monthly_price_release,
                is_active=True,
                version=1,
            )
        )
    sub_id = f"sub-{uuid4().hex[:12]}"
    db.add(
        UserSubscriptionDB(
            id=sub_id,
            user_id=user_id,
            plan_id=plan_id,
            status="active",
            started_at=started_at,
            current_period_start=started_at,
            current_period_end=period_end,
        )
    )
    return sub_id


# ---------------------------------------------------------------------------
# 1. M3 — Concurrent Video-Generation Idempotency
# ---------------------------------------------------------------------------


def test_concurrent_duplicate_video_requests_paid_plan_charges_once(tmp_path: Path):
    """Two simultaneous requests with the same idempotency_key on a paid plan
    (concurrency limit >= 2) must create exactly 1 job and charge credits once."""
    factory, engine = _build_concurrent_sqlite_factory(tmp_path, "m3_paid.db")
    user_id = "user-m3-creator"
    idempotency_key = f"idem-paid-{uuid4().hex}"
    initial_balance = 100_000
    worker_count = 2
    pre_lock_barrier = threading.Barrier(worker_count)

    results: list[tuple[str, Decimal, int]] = []
    errors: list[Exception] = []

    try:
        seed_db = factory()
        try:
            _seed_wan_pricing(seed_db)
            now = datetime.now(timezone.utc)
            _seed_plan_and_subscription(
                seed_db,
                user_id=user_id,
                plan_id="creator",
                plan_name="Creator",
                monthly_credits=2000,
                price_cents=1099,
                started_at=now - timedelta(days=1),
                period_end=now + timedelta(days=29),
                monthly_price_release=1099,
            )
            CreditRepository(seed_db).add_credits(
                user_id=user_id,
                amount_microcredits=initial_balance,
                entry_type="grant",
                reference_id="m3-paid-seed",
            )
            seed_db.commit()
        finally:
            seed_db.close()

        def worker():
            db = factory()
            try:
                svc = VideoCreationService(db)
                real_lookup = svc.job_manager.get_job_by_idempotency_key
                first_call = {"done": False}

                def synchronized_lookup(*args, **kwargs):
                    found = real_lookup(*args, **kwargs)
                    if not first_call["done"]:
                        first_call["done"] = True
                        # Force both threads past the pre-lock check simultaneously
                        pre_lock_barrier.wait(timeout=10)
                    return found

                svc.job_manager.get_job_by_idempotency_key = synchronized_lookup
                job, customer_value, charged = svc.create_video_job(
                    user_id=user_id,
                    prompt="A calm ocean sunset",
                    provider="fal",
                    model=WAN_MODEL,
                    duration_seconds=5,
                    generation_mode="text-to-video",
                    generation_settings={"resolution": "480p", "aspect_ratio": "16:9"},
                    idempotency_key=idempotency_key,
                )
                db.commit()
                results.append((job.id, customer_value, charged))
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
        assert len(results) == worker_count
        job_ids = {r[0] for r in results}
        assert len(job_ids) == 1
        customer_val = results[0][1]
        assert all(r[1] == customer_val for r in results)
        charged_amount = results[0][2]
        assert charged_amount > 0
        assert all(r[2] == charged_amount for r in results)

        verify_db = factory()
        try:
            jobs = list(
                verify_db.scalars(
                    select(VideoJobDB).where(VideoJobDB.user_id == user_id)
                ).all()
            )
            assert len(jobs) == 1
            assert jobs[0].id == results[0][0]

            repo = CreditRepository(verify_db)
            ledger = repo.get_ledger(user_id)
            assert repo.get_balance(user_id) == initial_balance - charged_amount
            assert repo.get_balance(user_id) == sum(e.amount_microcredits for e in ledger)
            gen_entries = [
                e for e in ledger if e.entry_type == "generation"
            ]
            assert len(gen_entries) == 1
            assert gen_entries[0].amount_microcredits == -charged_amount
            assert gen_entries[0].reference_id == jobs[0].id
        finally:
            verify_db.close()
    finally:
        engine.dispose()


def test_concurrent_duplicate_video_requests_free_plan_returns_existing_job(
    tmp_path: Path,
):
    """Two simultaneous requests with the same idempotency_key on the Free plan
    (concurrency limit = 1) must both return the single created job without
    raising VideoConcurrencyLimitExceeded or double-charging."""
    factory, engine = _build_concurrent_sqlite_factory(tmp_path, "m3_free.db")
    user_id = "user-m3-free"
    idempotency_key = f"idem-free-{uuid4().hex}"
    initial_balance = 100_000
    worker_count = 2
    pre_lock_barrier = threading.Barrier(worker_count)

    results: list[tuple[str, Decimal, int]] = []
    errors: list[Exception] = []

    try:
        seed_db = factory()
        try:
            _seed_wan_pricing(seed_db)
            CreditRepository(seed_db).add_credits(
                user_id=user_id,
                amount_microcredits=initial_balance,
                entry_type="grant",
                reference_id="m3-free-seed",
            )
            seed_db.commit()
        finally:
            seed_db.close()

        def worker():
            db = factory()
            try:
                svc = VideoCreationService(db)
                real_lookup = svc.job_manager.get_job_by_idempotency_key
                first_call = {"done": False}

                def synchronized_lookup(*args, **kwargs):
                    found = real_lookup(*args, **kwargs)
                    if not first_call["done"]:
                        first_call["done"] = True
                        pre_lock_barrier.wait(timeout=10)
                    return found

                svc.job_manager.get_job_by_idempotency_key = synchronized_lookup
                job, customer_value, charged = svc.create_video_job(
                    user_id=user_id,
                    prompt="A mountain sunrise",
                    provider="fal",
                    model=WAN_MODEL,
                    duration_seconds=5,
                    generation_mode="text-to-video",
                    generation_settings={"resolution": "480p", "aspect_ratio": "16:9"},
                    idempotency_key=idempotency_key,
                )
                db.commit()
                results.append((job.id, customer_value, charged))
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
        assert len(results) == worker_count
        assert results[0][0] == results[1][0]
        assert results[0][1] == results[1][1]
        charged_amount = results[0][2]
        assert results[1][2] == charged_amount

        verify_db = factory()
        try:
            job_count = verify_db.scalar(
                select(func.count())
                .select_from(VideoJobDB)
                .where(VideoJobDB.user_id == user_id)
            )
            assert job_count == 1
            repo = CreditRepository(verify_db)
            ledger = repo.get_ledger(user_id)
            assert repo.get_balance(user_id) == initial_balance - charged_amount
            assert repo.get_balance(user_id) == sum(e.amount_microcredits for e in ledger)
            gen_entries = [
                e for e in ledger if e.entry_type == "generation"
            ]
            assert len(gen_entries) == 1
        finally:
            verify_db.close()
    finally:
        engine.dispose()


def test_sequential_idempotent_video_request_behavior_preserved(tmp_path: Path):
    """Sequential duplicate submissions with the same idempotency_key continue
    to return the existing job and charge credits once."""
    factory, engine = _build_concurrent_sqlite_factory(tmp_path, "m3_seq.db")
    user_id = "user-m3-seq"
    idempotency_key = f"idem-seq-{uuid4().hex}"
    initial_balance = 100_000

    try:
        db = factory()
        try:
            _seed_wan_pricing(db)
            CreditRepository(db).add_credits(
                user_id=user_id,
                amount_microcredits=initial_balance,
                entry_type="grant",
                reference_id="m3-seq-seed",
            )
            db.commit()

            svc = VideoCreationService(db)
            job1, val1, charged1 = svc.create_video_job(
                user_id=user_id,
                prompt="Sequential test video",
                provider="fal",
                model=WAN_MODEL,
                duration_seconds=5,
                generation_mode="text-to-video",
                generation_settings={"resolution": "480p", "aspect_ratio": "16:9"},
                idempotency_key=idempotency_key,
            )
            db.commit()

            job2, val2, charged2 = svc.create_video_job(
                user_id=user_id,
                prompt="Sequential test video",
                provider="fal",
                model=WAN_MODEL,
                duration_seconds=5,
                generation_mode="text-to-video",
                generation_settings={"resolution": "480p", "aspect_ratio": "16:9"},
                idempotency_key=idempotency_key,
            )
            db.commit()

            assert job1.id == job2.id
            assert val1 == val2
            assert charged1 == charged2
            assert CreditRepository(db).get_balance(user_id) == initial_balance - charged1
        finally:
            db.close()
    finally:
        engine.dispose()


# ---------------------------------------------------------------------------
# 2. H2 — Subscription Credit-Expiry Concurrency
# ---------------------------------------------------------------------------


def test_concurrent_cycle1_renewal_and_video_deduction_preserve_consistency(
    tmp_path: Path,
):
    """Overlapping cycle-1 monthly renewal (with unused credit expiry) and a
    video-credit deduction must both succeed with exact balance/ledger consistency.

    Synchronizes both workers directly at the shared UserCreditAccountDB lock
    boundary with a tiny bonus (strictly smaller than the video charge) so a
    stale pre-deduction balance read cannot be masked by bonus credits, while
    still verifying source-aware expiry preserves non-subscription credits.
    """
    factory, engine = _build_concurrent_sqlite_factory(tmp_path, "h2_overlap.db")
    user_id = "user-h2-overlap"
    monthly_credits = 1099
    monthly_microcredits = monthly_credits * MICROCREDITS_PER_CREDIT
    # Strictly smaller than the video generation charge so it cannot mask H2,
    # yet non-zero to prove source-aware expiry never expires unrelated bonus credits.
    bonus_microcredits = 100
    now = datetime.now(timezone.utc)
    lock_boundary_barrier = threading.Barrier(2)
    boundary_hits = {"renewal": False, "video": False}

    renewal_result: list[str] = []
    video_result: list[tuple[str, int]] = []
    errors: list[Exception] = []

    try:
        seed_db = factory()
        try:
            _seed_wan_pricing(seed_db)
            sub_id = _seed_plan_and_subscription(
                seed_db,
                user_id=user_id,
                plan_id="creator",
                plan_name="Creator",
                monthly_credits=2000,
                price_cents=1099,
                started_at=now - timedelta(days=35),
                period_end=now + timedelta(days=330),
                monthly_price_release=monthly_credits,
            )
            credit_repo = CreditRepository(seed_db)
            credit_repo.add_credits(
                user_id=user_id,
                amount_microcredits=monthly_microcredits,
                entry_type=SUBSCRIPTION_RELEASE_ENTRY_TYPE,
                reference_id=sub_id,
                description="Creator monthly credits",
            )
            credit_repo.add_credits(
                user_id=user_id,
                amount_microcredits=bonus_microcredits,
                entry_type="bonus",
                reference_id="h2-bonus",
                description="Small bonus credits",
            )
            seed_db.commit()
        finally:
            seed_db.close()

        def renewal_worker():
            db = factory()
            try:
                svc = SubscriptionService(db)
                real_lock = svc._lock_credit_account

                def synchronized_lock(uid: str) -> None:
                    # create_account() has already loaded UserCreditAccountDB into
                    # this session's identity map with the pre-deduction balance.
                    boundary_hits["renewal"] = True
                    lock_boundary_barrier.wait(timeout=10)
                    real_lock(uid)

                svc._lock_credit_account = synchronized_lock
                entry = svc.release_monthly_credits(sub_id, now=now)
                assert entry is not None
                renewal_result.append(entry.id)
            except Exception as exc:
                db.rollback()
                errors.append(exc)
            finally:
                db.close()

        def video_worker():
            db = factory()
            try:
                svc = VideoCreationService(db)
                real_create_account = svc.credit_service.repository.create_account

                def synchronized_create_account(uid: str):
                    account = real_create_account(uid)
                    # Pause immediately before VideoCreationService acquires the
                    # shared UserCreditAccountDB lock.
                    boundary_hits["video"] = True
                    lock_boundary_barrier.wait(timeout=10)
                    return account

                svc.credit_service.repository.create_account = synchronized_create_account
                job, _, charged = svc.create_video_job(
                    user_id=user_id,
                    prompt="Concurrent renewal video",
                    provider="fal",
                    model=WAN_MODEL,
                    duration_seconds=5,
                    generation_mode="text-to-video",
                    generation_settings={"resolution": "480p", "aspect_ratio": "16:9"},
                )
                db.commit()
                video_result.append((job.id, charged))
            except Exception as exc:
                db.rollback()
                errors.append(exc)
            finally:
                db.close()

        t_renew = threading.Thread(target=renewal_worker)
        t_video = threading.Thread(target=video_worker)
        t_renew.start()
        t_video.start()
        t_renew.join()
        t_video.join()

        assert errors == []
        assert boundary_hits == {"renewal": True, "video": True}
        assert len(renewal_result) == 1
        assert len(video_result) == 1
        charged = video_result[0][1]
        # Guarantee the video deduction exceeds the bonus so a stale balance
        # read would have failed with Insufficient credits.
        assert charged > bonus_microcredits

        verify_db = factory()
        try:
            repo = CreditRepository(verify_db)
            ledger = repo.get_ledger(user_id)
            balance = repo.get_balance(user_id)

            expiry_entries = [
                e for e in ledger if e.entry_type == SUBSCRIPTION_EXPIRY_ENTRY_TYPE
            ]
            cycle1_releases = [
                e
                for e in ledger
                if e.entry_type == SUBSCRIPTION_RELEASE_ENTRY_TYPE
                and e.reference_id == f"{sub_id}:1"
            ]
            gen_entries = [e for e in ledger if e.entry_type == "generation"]

            assert len(expiry_entries) == 1
            assert len(cycle1_releases) == 1
            assert cycle1_releases[0].amount_microcredits == monthly_microcredits
            assert len(gen_entries) == 1
            assert gen_entries[0].amount_microcredits == -charged

            expired_amount = -expiry_entries[0].amount_microcredits
            expected_if_video_first = max(0, monthly_microcredits - charged)
            expected_if_renewal_first = monthly_microcredits
            # Source-aware expiry: never expires bonus credits in either lock order.
            assert expired_amount in (
                expected_if_video_first,
                expected_if_renewal_first,
            )
            assert 0 < expired_amount <= monthly_microcredits
            # Bonus credits are preserved regardless of lock order
            if expired_amount == expected_if_video_first:
                assert balance == monthly_microcredits + bonus_microcredits
            else:
                assert balance == monthly_microcredits + bonus_microcredits - charged
            # Exact balance equals sum of all ledger entries
            assert balance == sum(e.amount_microcredits for e in ledger)
            assert balance >= 0
        finally:
            verify_db.close()
    finally:
        engine.dispose()


def test_renewal_reads_fresh_post_lock_balance_after_concurrent_deduction(
    tmp_path: Path,
):
    """Deterministically simulate a concurrent deduction committing after
    SubscriptionService loaded the account into its ORM identity map but before
    acquiring the account lock; expiry must read the fresh balance and succeed."""
    factory, engine = _build_concurrent_sqlite_factory(tmp_path, "h2_stale_orm.db")
    user_id = "user-h2-stale-orm"
    monthly_credits = 499
    monthly_microcredits = monthly_credits * MICROCREDITS_PER_CREDIT
    deduction_amount = 10_000
    now = datetime.now(timezone.utc)

    try:
        seed_db = factory()
        try:
            sub_id = _seed_plan_and_subscription(
                seed_db,
                user_id=user_id,
                plan_id="starter",
                plan_name="Starter",
                monthly_credits=900,
                price_cents=499,
                started_at=now - timedelta(days=35),
                period_end=now + timedelta(days=330),
                monthly_price_release=monthly_credits,
            )
            CreditRepository(seed_db).add_credits(
                user_id=user_id,
                amount_microcredits=monthly_microcredits,
                entry_type=SUBSCRIPTION_RELEASE_ENTRY_TYPE,
                reference_id=sub_id,
                description="Starter monthly credits",
            )
            seed_db.commit()
        finally:
            seed_db.close()

        renew_db = factory()
        try:
            svc = SubscriptionService(renew_db)
            # Pre-load account into renew_db's ORM identity map (stale balance = 49_900)
            cached = svc.credit_repository.get_account(user_id)
            assert cached is not None
            assert cached.balance_microcredits == monthly_microcredits

            # Commit a concurrent deduction in an independent session before lock acquisition
            deduct_db = factory()
            try:
                CreditRepository(deduct_db).deduct_credits(
                    user_id=user_id,
                    amount_microcredits=deduction_amount,
                    entry_type="generation",
                    reference_id="job-concurrent-before-lock",
                )
                deduct_db.commit()
            finally:
                deduct_db.close()

            # Without fresh post-lock balance reading, this would try to deduct 49_900
            # from 39_900 and fail with ValueError("Insufficient credits.")
            release_entry = svc.release_monthly_credits(sub_id, now=now)
            assert release_entry is not None
            assert release_entry.amount_microcredits == monthly_microcredits
        finally:
            renew_db.close()

        verify_db = factory()
        try:
            repo = CreditRepository(verify_db)
            ledger = repo.get_ledger(user_id)
            expiry_entries = [
                e for e in ledger if e.entry_type == SUBSCRIPTION_EXPIRY_ENTRY_TYPE
            ]
            assert len(expiry_entries) == 1
            # Only the remaining 39_900 (not stale 49_900) was expired
            assert expiry_entries[0].amount_microcredits == -(
                monthly_microcredits - deduction_amount
            )
            # New cycle-1 release leaves exact monthly_microcredits balance
            assert repo.get_balance(user_id) == monthly_microcredits
            assert repo.get_balance(user_id) == sum(e.amount_microcredits for e in ledger)
        finally:
            verify_db.close()
    finally:
        engine.dispose()


def test_concurrent_duplicate_cycle1_release_creates_single_expiry_and_release(
    tmp_path: Path,
):
    """Concurrent duplicate release_monthly_credits() calls for cycle 1 must
    all succeed idempotently with exactly one expiry and one release entry."""
    factory, engine = _build_concurrent_sqlite_factory(tmp_path, "h2_dup_release.db")
    user_id = "user-h2-dup"
    monthly_credits = 499
    monthly_microcredits = monthly_credits * MICROCREDITS_PER_CREDIT
    now = datetime.now(timezone.utc)
    worker_count = 4
    pre_lock_barrier = threading.Barrier(worker_count)

    returned_ids: list[str] = []
    errors: list[Exception] = []

    try:
        seed_db = factory()
        try:
            sub_id = _seed_plan_and_subscription(
                seed_db,
                user_id=user_id,
                plan_id="starter",
                plan_name="Starter",
                monthly_credits=900,
                price_cents=499,
                started_at=now - timedelta(days=35),
                period_end=now + timedelta(days=330),
                monthly_price_release=monthly_credits,
            )
            CreditRepository(seed_db).add_credits(
                user_id=user_id,
                amount_microcredits=monthly_microcredits,
                entry_type=SUBSCRIPTION_RELEASE_ENTRY_TYPE,
                reference_id=sub_id,
                description="Starter monthly credits",
            )
            seed_db.commit()
        finally:
            seed_db.close()

        def worker():
            db = factory()
            try:
                svc = SubscriptionService(db)
                real_find = svc._find_release
                first_call = {"done": False}

                def synchronized_find(*args, **kwargs):
                    found = real_find(*args, **kwargs)
                    if not first_call["done"]:
                        first_call["done"] = True
                        pre_lock_barrier.wait(timeout=10)
                    return found

                svc._find_release = synchronized_find
                entry = svc.release_monthly_credits(sub_id, now=now)
                assert entry is not None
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
        assert len(returned_ids) == worker_count
        assert len(set(returned_ids)) == 1

        verify_db = factory()
        try:
            repo = CreditRepository(verify_db)
            ledger = repo.get_ledger(user_id)
            expiry_entries = [
                e for e in ledger if e.entry_type == SUBSCRIPTION_EXPIRY_ENTRY_TYPE
            ]
            cycle1_releases = [
                e
                for e in ledger
                if e.entry_type == SUBSCRIPTION_RELEASE_ENTRY_TYPE
                and e.reference_id == f"{sub_id}:1"
            ]
            assert len(expiry_entries) == 1
            assert expiry_entries[0].amount_microcredits == -monthly_microcredits
            assert len(cycle1_releases) == 1
            assert cycle1_releases[0].amount_microcredits == monthly_microcredits
            assert repo.get_balance(user_id) == monthly_microcredits
            assert repo.get_balance(user_id) == sum(e.amount_microcredits for e in ledger)
        finally:
            verify_db.close()
    finally:
        engine.dispose()


def test_cycle0_subscription_creation_and_release_preserved(tmp_path: Path):
    """Creating a Free subscription continues to initialize the account, grant
    cycle-0 credits once without expiry, and keep balance reconciled."""
    factory, engine = _build_concurrent_sqlite_factory(tmp_path, "h2_cycle0.db")
    user_id = "user-h2-free-cycle0"

    try:
        db = factory()
        try:
            db.add(
                PlanDB(
                    id="free",
                    name="Free",
                    monthly_credits=100,
                    price_cents=0,
                    is_active=True,
                )
            )
            db.commit()

            svc = SubscriptionService(db)
            sub = svc.create_subscription(user_id=user_id, plan_id="free")
            assert sub.status == "active"

            # Re-calling release_monthly_credits during cycle 0 is idempotent
            entry = svc.release_monthly_credits(sub.id)
            assert entry is not None

            repo = CreditRepository(db)
            ledger = repo.get_ledger(user_id)
            assert len(ledger) == 1
            assert ledger[0].entry_type == SUBSCRIPTION_RELEASE_ENTRY_TYPE
            assert ledger[0].amount_microcredits == 100 * MICROCREDITS_PER_CREDIT
            assert repo.get_balance(user_id) == 100 * MICROCREDITS_PER_CREDIT
        finally:
            db.close()
    finally:
        engine.dispose()


def test_expiry_preserves_bonus_credits_when_video_deduction_precedes_renewal(
    tmp_path: Path,
):
    """Worked example: 109,900 subscription + 100 bonus, followed by 5,000 video
    deduction before cycle-1 renewal must expire only 104,900 (preserving the
    100 bonus) and end at 110,000 after the +109,900 cycle-1 release."""
    factory, engine = _build_concurrent_sqlite_factory(tmp_path, "h2_bonus_preserve.db")
    user_id = "user-h2-bonus-preserve"
    monthly_credits = 1099
    monthly_microcredits = monthly_credits * MICROCREDITS_PER_CREDIT
    bonus_microcredits = 100
    deduction = 5_000
    now = datetime.now(timezone.utc)

    try:
        db = factory()
        try:
            sub_id = _seed_plan_and_subscription(
                db,
                user_id=user_id,
                plan_id="creator",
                plan_name="Creator",
                monthly_credits=2000,
                price_cents=1099,
                started_at=now - timedelta(days=35),
                period_end=now + timedelta(days=330),
                monthly_price_release=monthly_credits,
            )
            repo = CreditRepository(db)
            repo.add_credits(
                user_id=user_id,
                amount_microcredits=monthly_microcredits,
                entry_type=SUBSCRIPTION_RELEASE_ENTRY_TYPE,
                reference_id=sub_id,
                description="Creator monthly credits",
            )
            repo.add_credits(
                user_id=user_id,
                amount_microcredits=bonus_microcredits,
                entry_type="bonus",
                reference_id="bonus-preserve-1",
                description="Non-expiring bonus",
            )
            # Video deduction occurs before renewal expiry
            repo.deduct_credits(
                user_id=user_id,
                amount_microcredits=deduction,
                entry_type="generation",
                reference_id="video-before-renewal",
            )
            db.commit()

            svc = SubscriptionService(db)
            release = svc.release_monthly_credits(sub_id, now=now)
            assert release is not None

            ledger = repo.get_ledger(user_id)
            expiry_entries = [
                e for e in ledger if e.entry_type == SUBSCRIPTION_EXPIRY_ENTRY_TYPE
            ]
            assert len(expiry_entries) == 1
            assert expiry_entries[0].amount_microcredits == -(
                monthly_microcredits - deduction
            )
            # 100 bonus preserved + 109,900 cycle-1 release = 110,000
            assert repo.get_balance(user_id) == monthly_microcredits + bonus_microcredits
            assert repo.get_balance(user_id) == sum(e.amount_microcredits for e in ledger)
        finally:
            db.close()
    finally:
        engine.dispose()
