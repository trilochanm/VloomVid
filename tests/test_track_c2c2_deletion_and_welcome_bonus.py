"""Isolated regression and concurrency tests for PRISMXP Track C2-C2 (H4 + H1).

All tests execute strictly against disposable SQLite databases created under
pytest ``tmp_path``. No test connects to or mutates any project database.

Note: SQLite tests verify savepoint rollback, exception handling, and
deterministic UUID5 idempotency under SQLite WAL mode. They do NOT substitute
for live PostgreSQL 16 runtime verification of ``InFailedSqlTransaction``.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
import sqlite3
import threading
from uuid import NAMESPACE_URL, uuid4, uuid5

import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import sessionmaker

from backend.api.auth_routes import (
    _handle_oauth_auth,
    _welcome_bonus_entry_id,
    register,
)
from backend.api.auth_schemas import RegisterRequest
from backend.auth.jwt import decode_access_token
from backend.auth.oauth import VerifiedOAuthUser
from backend.auth.password import hash_password
from backend.config import settings
from backend.database.connection import Base
from backend.database.models import (
    CreditLedgerEntryDB,
    UserCreditAccountDB,
    UserDB,
    VideoJobDB,
)
from backend.database.repository import CreditRepository, VideoJobRepository
from backend.database.user_repository import UserRepository
from backend.providers.fal import FalVideoProvider
from backend.services.account_deletion_service import (
    AccountDeletionService,
    ActiveGenerationsProcessingError,
)
from backend.services.credit_service import CreditService


def _build_sqlite_factory(tmp_path: Path, name: str = "track_c2c2.db"):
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


def _seed_user_with_job(
    db,
    *,
    raw_password: str,
    job_status: str,
    provider: str = "mock",
    provider_request_id: str | None = None,
    started_at: datetime | None = None,
) -> tuple[UserDB, VideoJobDB]:
    user_id = str(uuid4())
    user = UserRepository(db).create(
        user_id=user_id,
        email=f"c2c2-{user_id[:8]}@example.com",
        password_hash=hash_password(raw_password),
        is_active=True,
    )
    credit_service = CreditService(db)
    credit_service.grant_credits(
        user_id=user_id,
        amount_microcredits=10_000,
        entry_type="welcome_bonus",
        reference_id=f"welcome_{user_id}",
    )
    job_id = f"job-{uuid4().hex[:10]}"
    job = VideoJobRepository(db).create(
        job_id=job_id,
        user_id=user_id,
        prompt="C2-C2 deletion test job",
        provider=provider,
        model="fal-ai/wan-25-preview/text-to-video",
        duration_seconds=5,
        status=job_status,
    )
    if provider_request_id is not None:
        job.provider_request_id = provider_request_id
    if started_at is not None:
        job.started_at = started_at
    credit_service.charge_credits(
        user_id=user_id,
        amount_microcredits=2_500,
        reference_id=job_id,
    )
    db.commit()
    return user, job


# ---------------------------------------------------------------------------
# 1. H4 — Account Deletion Refund Savepoint Isolation
# ---------------------------------------------------------------------------


def test_failed_queued_job_refund_rolls_back_savepoint_and_completes_deletion(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """A DB error during queued-job refund must roll back only its savepoint
    and leave the outer account-deletion transaction healthy to commit."""
    factory, engine = _build_sqlite_factory(tmp_path, "h4_queued.db")
    raw_password = "DeleteQueued123!"
    canary_entry_id = f"canary-queued-{uuid4().hex[:8]}"

    try:
        db = factory()
        try:
            user, job = _seed_user_with_job(
                db, raw_password=raw_password, job_status="queued"
            )
            user_id, job_id = user.id, job.id

            service = AccountDeletionService(db)
            nested_calls = {"count": 0}
            real_begin_nested = db.begin_nested

            def spy_begin_nested(*args, **kwargs):
                nested_calls["count"] += 1
                return real_begin_nested(*args, **kwargs)

            def failing_refund(job_id: str):
                # Write a canary row inside the savepoint, then fail with a DB error
                db.add(
                    CreditLedgerEntryDB(
                        id=canary_entry_id,
                        user_id=user_id,
                        amount_microcredits=2_500,
                        entry_type="refund",
                        reference_id=job_id,
                        description="Canary partial refund that must roll back",
                    )
                )
                db.flush()
                raise OperationalError("SELECT 1", {}, Exception("simulated DB error"))

            monkeypatch.setattr(db, "begin_nested", spy_begin_nested)
            monkeypatch.setattr(
                service.credit_service, "refund_failed_generation", failing_refund
            )

            service.delete_account(user=user, password=raw_password)
            assert nested_calls["count"] >= 1
        finally:
            db.close()

        verify_db = factory()
        try:
            deleted_user = verify_db.get(UserDB, user_id)
            assert deleted_user is not None
            assert deleted_user.is_active is False
            assert deleted_user.email == f"deleted_{user_id}@deleted.local"

            account = verify_db.get(UserCreditAccountDB, user_id)
            assert account is not None
            assert account.balance_microcredits == 0

            cancelled_job = verify_db.get(VideoJobDB, job_id)
            assert cancelled_job is not None
            assert cancelled_job.status == "cancelled"

            # Savepoint rolled back the partial canary refund entry
            assert verify_db.get(CreditLedgerEntryDB, canary_entry_id) is None
        finally:
            verify_db.close()
    finally:
        engine.dispose()


def test_failed_stale_processing_job_refund_rolls_back_savepoint_and_completes_deletion(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """A DB error during stale-processing job refund must roll back only its
    savepoint and allow account deletion to complete and commit."""
    factory, engine = _build_sqlite_factory(tmp_path, "h4_stale.db")
    raw_password = "DeleteStale123!"
    canary_entry_id = f"canary-stale-{uuid4().hex[:8]}"
    stale_started_at = datetime.now(timezone.utc) - timedelta(hours=2)

    try:
        db = factory()
        try:
            user, job = _seed_user_with_job(
                db,
                raw_password=raw_password,
                job_status="processing",
                provider="fal",
                provider_request_id=None,
                started_at=stale_started_at,
            )
            user_id, job_id = user.id, job.id

            service = AccountDeletionService(db)
            nested_calls = {"count": 0}
            real_begin_nested = db.begin_nested

            def spy_begin_nested(*args, **kwargs):
                nested_calls["count"] += 1
                return real_begin_nested(*args, **kwargs)

            def failing_refund(job_id: str):
                db.add(
                    CreditLedgerEntryDB(
                        id=canary_entry_id,
                        user_id=user_id,
                        amount_microcredits=2_500,
                        entry_type="refund",
                        reference_id=job_id,
                        description="Canary stale refund that must roll back",
                    )
                )
                db.flush()
                raise OperationalError("SELECT 1", {}, Exception("simulated DB error"))

            monkeypatch.setattr(db, "begin_nested", spy_begin_nested)
            monkeypatch.setattr(
                service.credit_service, "refund_failed_generation", failing_refund
            )

            service.delete_account(user=user, password=raw_password)
            assert nested_calls["count"] >= 1
        finally:
            db.close()

        verify_db = factory()
        try:
            deleted_user = verify_db.get(UserDB, user_id)
            assert deleted_user is not None
            assert deleted_user.is_active is False

            account = verify_db.get(UserCreditAccountDB, user_id)
            assert account is not None
            assert account.balance_microcredits == 0

            failed_job = verify_db.get(VideoJobDB, job_id)
            assert failed_job is not None
            assert failed_job.status == "failed"

            assert verify_db.get(CreditLedgerEntryDB, canary_entry_id) is None
        finally:
            verify_db.close()
    finally:
        engine.dispose()


def test_failed_cancelled_fal_job_refund_rolls_back_savepoint_and_completes_deletion(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """A DB error during refund of a cancelled Fal processing job must roll back
    only its savepoint and allow account deletion to complete and commit."""
    factory, engine = _build_sqlite_factory(tmp_path, "h4_fal.db")
    raw_password = "DeleteFal123!"
    canary_entry_id = f"canary-fal-{uuid4().hex[:8]}"
    cancel_calls: list[tuple[str, str]] = []

    def fake_cancel_request(model_id: str, request_id: str):
        cancel_calls.append((model_id, request_id))

    monkeypatch.setattr(FalVideoProvider, "cancel_request", staticmethod(fake_cancel_request))

    try:
        db = factory()
        try:
            user, job = _seed_user_with_job(
                db,
                raw_password=raw_password,
                job_status="processing",
                provider="fal",
                provider_request_id="fal-req-c2c2-001",
                started_at=datetime.now(timezone.utc),
            )
            user_id, job_id = user.id, job.id

            service = AccountDeletionService(db)
            nested_calls = {"count": 0}
            real_begin_nested = db.begin_nested

            def spy_begin_nested(*args, **kwargs):
                nested_calls["count"] += 1
                return real_begin_nested(*args, **kwargs)

            def failing_refund(job_id: str):
                db.add(
                    CreditLedgerEntryDB(
                        id=canary_entry_id,
                        user_id=user_id,
                        amount_microcredits=2_500,
                        entry_type="refund",
                        reference_id=job_id,
                        description="Canary fal refund that must roll back",
                    )
                )
                db.flush()
                raise OperationalError("SELECT 1", {}, Exception("simulated DB error"))

            monkeypatch.setattr(db, "begin_nested", spy_begin_nested)
            monkeypatch.setattr(
                service.credit_service, "refund_failed_generation", failing_refund
            )

            service.delete_account(user=user, password=raw_password)
            assert cancel_calls == [("fal-ai/wan-25-preview/text-to-video", "fal-req-c2c2-001")]
            assert nested_calls["count"] >= 1
        finally:
            db.close()

        verify_db = factory()
        try:
            deleted_user = verify_db.get(UserDB, user_id)
            assert deleted_user is not None
            assert deleted_user.is_active is False

            account = verify_db.get(UserCreditAccountDB, user_id)
            assert account is not None
            assert account.balance_microcredits == 0

            cancelled_job = verify_db.get(VideoJobDB, job_id)
            assert cancelled_job is not None
            assert cancelled_job.status == "cancelled"

            assert verify_db.get(CreditLedgerEntryDB, canary_entry_id) is None
        finally:
            verify_db.close()
    finally:
        engine.dispose()


def test_fal_local_db_flush_failure_not_swallowed_as_provider_cancel_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """If FalVideoProvider.cancel_request() succeeds but the subsequent local
    db.flush() fails, the DB error must propagate rather than being swallowed
    as a provider cancellation failure (ActiveGenerationsProcessingError)."""
    factory, engine = _build_sqlite_factory(tmp_path, "h4_fal_flush.db")
    raw_password = "DeleteFalFlush123!"

    monkeypatch.setattr(
        FalVideoProvider,
        "cancel_request",
        staticmethod(lambda model_id, request_id: None),
    )

    try:
        db = factory()
        try:
            user, _job = _seed_user_with_job(
                db,
                raw_password=raw_password,
                job_status="processing",
                provider="fal",
                provider_request_id="fal-req-flush-err",
                started_at=datetime.now(timezone.utc),
            )
            service = AccountDeletionService(db)

            def failing_flush(*args, **kwargs):
                raise OperationalError(
                    "UPDATE video_jobs", {}, Exception("simulated flush error")
                )

            monkeypatch.setattr(db, "flush", failing_flush)

            with pytest.raises(OperationalError) as exc_info:
                service.delete_account(user=user, password=raw_password)
            assert not isinstance(exc_info.value, ActiveGenerationsProcessingError)
            db.rollback()
        finally:
            db.close()
    finally:
        engine.dispose()


# ---------------------------------------------------------------------------
# 2. H1 — Deterministic Welcome-Bonus Ledger Entry IDs
# ---------------------------------------------------------------------------


def test_password_registration_uses_deterministic_welcome_bonus_entry_id(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """Password registration must grant welcome_bonus using deterministic UUID5 entry_id."""
    factory, engine = _build_sqlite_factory(tmp_path, "h1_password.db")
    monkeypatch.setattr(settings, "WELCOME_CREDITS_MICROCREDITS", 10_000)

    try:
        db = factory()
        try:
            email = f"h1-pw-{uuid4().hex[:8]}@example.com"
            response = register(
                RegisterRequest(email=email, password="StrongPassword123!"),
                db=db,
            )
            assert response.email == email
            assert response.is_active is True
            assert response.created_at is not None

            expected_entry_id = str(
                uuid5(NAMESPACE_URL, f"welcome-bonus:{response.id}")
            )
            assert _welcome_bonus_entry_id(response.id) == expected_entry_id

            ledger = CreditRepository(db).get_ledger(response.id)
            assert len(ledger) == 1
            assert ledger[0].id == expected_entry_id
            assert ledger[0].entry_type == "welcome_bonus"
            assert ledger[0].amount_microcredits == 10_000
            assert ledger[0].reference_id == f"welcome_{response.id}"
            assert CreditRepository(db).get_balance(response.id) == 10_000
        finally:
            db.close()
    finally:
        engine.dispose()


def test_oauth_registration_uses_deterministic_welcome_bonus_entry_id(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """OAuth registration must grant welcome_bonus using deterministic UUID5 entry_id."""
    factory, engine = _build_sqlite_factory(tmp_path, "h1_oauth.db")
    monkeypatch.setattr(settings, "WELCOME_CREDITS_MICROCREDITS", 10_000)

    try:
        db = factory()
        try:
            verified = VerifiedOAuthUser(
                provider="google",
                provider_user_id=f"google-sub-{uuid4().hex[:8]}",
                email=f"h1-oauth-{uuid4().hex[:8]}@example.com",
                email_verified=True,
                raw_claims={},
            )
            response = _handle_oauth_auth(verified=verified, db=db)
            assert response.token_type == "bearer"
            payload = decode_access_token(response.access_token)
            user_id = payload["sub"]

            expected_entry_id = str(
                uuid5(NAMESPACE_URL, f"welcome-bonus:{user_id}")
            )
            assert _welcome_bonus_entry_id(user_id) == expected_entry_id

            ledger = CreditRepository(db).get_ledger(user_id)
            assert len(ledger) == 1
            assert ledger[0].id == expected_entry_id
            assert ledger[0].entry_type == "welcome_bonus"
            assert ledger[0].amount_microcredits == 10_000
            assert ledger[0].reference_id == f"welcome_{user_id}"
            assert CreditRepository(db).get_balance(user_id) == 10_000
        finally:
            db.close()
    finally:
        engine.dispose()


def test_sequential_duplicate_welcome_bonus_grants_increment_balance_once(
    tmp_path: Path,
):
    """Sequential duplicate welcome_bonus grants with the deterministic entry_id
    must not increment the balance twice."""
    factory, engine = _build_sqlite_factory(tmp_path, "h1_seq_dup.db")
    user_id = f"user-h1-seq-{uuid4().hex[:8]}"
    entry_id = _welcome_bonus_entry_id(user_id)

    try:
        db = factory()
        try:
            repo = CreditRepository(db)
            first = repo.add_credits(
                user_id=user_id,
                amount_microcredits=10_000,
                entry_type="welcome_bonus",
                reference_id=f"welcome_{user_id}",
                description="Welcome bonus credits",
                entry_id=entry_id,
            )
            second = repo.add_credits(
                user_id=user_id,
                amount_microcredits=10_000,
                entry_type="welcome_bonus",
                reference_id=f"welcome_{user_id}",
                description="Welcome bonus credits",
                entry_id=entry_id,
            )
            db.commit()

            assert first.id == second.id == entry_id
            assert repo.get_balance(user_id) == 10_000
            assert len(repo.get_ledger(user_id)) == 1
        finally:
            db.close()
    finally:
        engine.dispose()


def test_concurrent_duplicate_welcome_bonus_grants_produce_single_bonus_and_ledger_entry(
    tmp_path: Path,
):
    """Barrier-synchronized concurrent welcome_bonus grants for the same user_id
    using the deterministic entry_id must produce one effective bonus and one ledger entry."""
    factory, engine = _build_sqlite_factory(tmp_path, "h1_concurrent_dup.db")
    user_id = f"user-h1-conc-{uuid4().hex[:8]}"
    entry_id = _welcome_bonus_entry_id(user_id)
    worker_count = 6
    barrier = threading.Barrier(worker_count)
    returned_ids: list[str] = []
    errors: list[Exception] = []

    try:
        def worker():
            db = factory()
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

        verify_db = factory()
        try:
            repo = CreditRepository(verify_db)
            ledger = repo.get_ledger(user_id)
            assert repo.get_balance(user_id) == 10_000
            assert len(ledger) == 1
            assert ledger[0].id == entry_id
            assert sum(e.amount_microcredits for e in ledger) == 10_000
        finally:
            verify_db.close()
    finally:
        engine.dispose()


def test_legacy_random_uuid4_welcome_bonus_prevents_second_grant(tmp_path: Path):
    """A pre-existing welcome_bonus row with a random UUID4 ID must still be
    recognized by the preserved ledger check and prevent a second welcome bonus."""
    factory, engine = _build_sqlite_factory(tmp_path, "h1_legacy.db")
    user_id = f"user-h1-legacy-{uuid4().hex[:8]}"
    legacy_random_id = str(uuid4())
    deterministic_id = _welcome_bonus_entry_id(user_id)
    assert legacy_random_id != deterministic_id

    try:
        db = factory()
        try:
            repo = CreditRepository(db)
            repo.add_credits(
                user_id=user_id,
                amount_microcredits=10_000,
                entry_type="welcome_bonus",
                reference_id=f"welcome_{user_id}",
                description="Legacy welcome bonus credits",
                entry_id=legacy_random_id,
            )
            db.commit()

            # Simulate the preserved check used in auth_routes.py
            existing_ledger = repo.get_ledger(user_id)
            has_welcome_bonus = any(
                entry.entry_type == "welcome_bonus" for entry in existing_ledger
            )
            assert has_welcome_bonus is True
            if not has_welcome_bonus:
                repo.add_credits(
                    user_id=user_id,
                    amount_microcredits=10_000,
                    entry_type="welcome_bonus",
                    reference_id=f"welcome_{user_id}",
                    description="Welcome bonus credits",
                    entry_id=deterministic_id,
                )
            db.commit()

            assert repo.get_balance(user_id) == 10_000
            ledger = repo.get_ledger(user_id)
            assert len(ledger) == 1
            assert ledger[0].id == legacy_random_id
            assert db.scalar(
                select(CreditLedgerEntryDB).where(
                    CreditLedgerEntryDB.id == deterministic_id
                )
            ) is None
        finally:
            db.close()
    finally:
        engine.dispose()
