"""Isolated concurrency and atomicity tests for Phase 1B Track C2-B.

All tests execute strictly against disposable SQLite databases created under
pytest ``tmp_path``. No test connects to or mutates any project database.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
import sqlite3
import threading
import time

import pytest
from sqlalchemy import create_engine, event, func, inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from backend.database.connection import Base
from backend.database.models import CreditLedgerEntryDB, UserCreditAccountDB, UserDB
from backend.database.repository import CreditRepository


def _build_concurrent_sqlite_factory(tmp_path: Path, name: str = "track_c2b.db"):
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


# ---------------------------------------------------------------------------
# 1. Account Creation (C2)
# ---------------------------------------------------------------------------


def test_create_account_normal_and_repeated_returns_existing(tmp_path: Path):
    factory, engine = _build_concurrent_sqlite_factory(tmp_path)
    try:
        db = factory()
        try:
            repo = CreditRepository(db)
            first = repo.create_account("user-normal-1")
            assert first.user_id == "user-normal-1"
            assert first.balance_microcredits == 0
            assert first.created_at is not None
            assert first.updated_at is not None

            second = repo.create_account("user-normal-1")
            assert second.user_id == first.user_id
            db.commit()

            count = db.scalar(
                select(func.count())
                .select_from(UserCreditAccountDB)
                .where(UserCreditAccountDB.user_id == "user-normal-1")
            )
            assert count == 1
        finally:
            db.close()
    finally:
        engine.dispose()


def test_concurrent_account_creation_produces_single_account(tmp_path: Path):
    factory, engine = _build_concurrent_sqlite_factory(tmp_path)
    worker_count = 6
    barrier = threading.Barrier(worker_count)
    errors: list[Exception] = []
    returned_ids: list[str] = []

    def create_worker():
        db = factory()
        try:
            repo = CreditRepository(db)
            barrier.wait()
            account = repo.create_account("user-concurrent-create")
            db.commit()
            returned_ids.append(account.user_id)
        except Exception as exc:
            db.rollback()
            errors.append(exc)
        finally:
            db.close()

    try:
        threads = [threading.Thread(target=create_worker) for _ in range(worker_count)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert errors == []
        assert returned_ids == ["user-concurrent-create"] * worker_count

        verify_db = factory()
        try:
            count = verify_db.scalar(
                select(func.count())
                .select_from(UserCreditAccountDB)
                .where(UserCreditAccountDB.user_id == "user-concurrent-create")
            )
            assert count == 1
        finally:
            verify_db.close()
    finally:
        engine.dispose()


def test_concurrent_first_time_credit_grants_succeed_with_exact_balance(tmp_path: Path):
    factory, engine = _build_concurrent_sqlite_factory(tmp_path)
    worker_count = 6
    grant_amount = 250
    barrier = threading.Barrier(worker_count)
    errors: list[Exception] = []

    def grant_worker(idx: int):
        db = factory()
        try:
            repo = CreditRepository(db)
            barrier.wait()
            repo.add_credits(
                user_id="user-first-grant",
                amount_microcredits=grant_amount,
                entry_type="grant",
                reference_id=f"first-grant-{idx}",
                description=f"Initial grant {idx}",
            )
            db.commit()
        except Exception as exc:
            db.rollback()
            errors.append(exc)
        finally:
            db.close()

    try:
        threads = [threading.Thread(target=grant_worker, args=(i,)) for i in range(worker_count)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert errors == []

        verify_db = factory()
        try:
            repo = CreditRepository(verify_db)
            expected = worker_count * grant_amount
            assert repo.get_balance("user-first-grant") == expected
            ledger_sum = verify_db.scalar(
                select(func.sum(CreditLedgerEntryDB.amount_microcredits)).where(
                    CreditLedgerEntryDB.user_id == "user-first-grant"
                )
            )
            assert ledger_sum == expected
        finally:
            verify_db.close()
    finally:
        engine.dispose()


# ---------------------------------------------------------------------------
# 2. Atomic Credit Grants, Deductions, Rollback & ORM Freshness (C1, M1)
# ---------------------------------------------------------------------------


def test_multiple_concurrent_grants_preserve_exact_balance_and_ledger_sum(tmp_path: Path):
    factory, engine = _build_concurrent_sqlite_factory(tmp_path)
    user_id = "user-concurrent-grants"
    amounts = [100, 200, 300, 400, 500, 600, 700, 800]
    barrier = threading.Barrier(len(amounts))
    errors: list[Exception] = []

    try:
        seed_db = factory()
        try:
            CreditRepository(seed_db).create_account(user_id)
            seed_db.commit()
        finally:
            seed_db.close()

        def grant_worker(idx: int, amount: int):
            db = factory()
            try:
                repo = CreditRepository(db)
                # Load account first to simulate ORM identity-map read before write
                _ = repo.get_balance(user_id)
                barrier.wait()
                repo.add_credits(
                    user_id=user_id,
                    amount_microcredits=amount,
                    entry_type="grant",
                    reference_id=f"grant-{idx}",
                )
                db.commit()
            except Exception as exc:
                db.rollback()
                errors.append(exc)
            finally:
                db.close()

        threads = [
            threading.Thread(target=grant_worker, args=(i, amt))
            for i, amt in enumerate(amounts)
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert errors == []

        verify_db = factory()
        try:
            repo = CreditRepository(verify_db)
            expected = sum(amounts)
            assert repo.get_balance(user_id) == expected
            ledger = repo.get_ledger(user_id)
            assert len(ledger) == len(amounts)
            assert sum(e.amount_microcredits for e in ledger) == expected
        finally:
            verify_db.close()
    finally:
        engine.dispose()


def test_concurrent_grants_and_deductions_preserve_exact_net_balance(tmp_path: Path):
    factory, engine = _build_concurrent_sqlite_factory(tmp_path)
    user_id = "user-mixed-ops"
    initial_balance = 5000
    grants = [300, 450, 250, 500]
    deductions = [200, 150, 350, 100]
    barrier = threading.Barrier(len(grants) + len(deductions))
    errors: list[Exception] = []

    try:
        seed_db = factory()
        try:
            CreditRepository(seed_db).add_credits(
                user_id=user_id,
                amount_microcredits=initial_balance,
                entry_type="grant",
                reference_id="initial-seed",
            )
            seed_db.commit()
        finally:
            seed_db.close()

        def grant_worker(idx: int, amount: int):
            db = factory()
            try:
                repo = CreditRepository(db)
                barrier.wait()
                repo.add_credits(
                    user_id=user_id,
                    amount_microcredits=amount,
                    entry_type="grant",
                    reference_id=f"mixed-grant-{idx}",
                )
                db.commit()
            except Exception as exc:
                db.rollback()
                errors.append(exc)
            finally:
                db.close()

        def deduct_worker(idx: int, amount: int):
            db = factory()
            try:
                repo = CreditRepository(db)
                barrier.wait()
                repo.deduct_credits(
                    user_id=user_id,
                    amount_microcredits=amount,
                    entry_type="generation",
                    reference_id=f"mixed-deduct-{idx}",
                )
                db.commit()
            except Exception as exc:
                db.rollback()
                errors.append(exc)
            finally:
                db.close()

        threads = [
            threading.Thread(target=grant_worker, args=(i, amt))
            for i, amt in enumerate(grants)
        ] + [
            threading.Thread(target=deduct_worker, args=(i, amt))
            for i, amt in enumerate(deductions)
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert errors == []

        verify_db = factory()
        try:
            repo = CreditRepository(verify_db)
            expected_net = initial_balance + sum(grants) - sum(deductions)
            assert repo.get_balance(user_id) == expected_net
            ledger_sum = verify_db.scalar(
                select(func.sum(CreditLedgerEntryDB.amount_microcredits)).where(
                    CreditLedgerEntryDB.user_id == user_id
                )
            )
            assert ledger_sum == expected_net
        finally:
            verify_db.close()
    finally:
        engine.dispose()


def test_failed_outer_transaction_rolls_back_both_balance_and_ledger(tmp_path: Path):
    factory, engine = _build_concurrent_sqlite_factory(tmp_path)
    user_id = "user-rollback"
    try:
        seed_db = factory()
        try:
            CreditRepository(seed_db).add_credits(
                user_id=user_id,
                amount_microcredits=1000,
                entry_type="grant",
                reference_id="base-grant",
            )
            seed_db.commit()
        finally:
            seed_db.close()

        tx_db = factory()
        try:
            repo = CreditRepository(tx_db)
            repo.add_credits(
                user_id=user_id,
                amount_microcredits=750,
                entry_type="grant",
                reference_id="rolled-back-grant",
            )
            assert repo.get_balance(user_id) == 1750
            tx_db.rollback()
        finally:
            tx_db.close()

        verify_db = factory()
        try:
            repo = CreditRepository(verify_db)
            assert repo.get_balance(user_id) == 1000
            ledger = repo.get_ledger(user_id)
            assert len(ledger) == 1
            assert ledger[0].reference_id == "base-grant"
        finally:
            verify_db.close()
    finally:
        engine.dispose()


def test_same_session_get_balance_freshness_updated_at_and_unrelated_orm_untouched(
    tmp_path: Path,
):
    factory, engine = _build_concurrent_sqlite_factory(tmp_path)
    user_id = "user-orm-fresh"
    try:
        db = factory()
        try:
            # Create an unrelated ORM object in the same session to verify it is NOT expired
            unrelated_user = UserDB(
                id="unrelated-user-1",
                email="unrelated@example.com",
                password_hash="hash",
                is_active=True,
            )
            db.add(unrelated_user)
            repo = CreditRepository(db)
            account = repo.create_account(user_id)
            old_ts = datetime.now(timezone.utc) - timedelta(hours=1)
            account.updated_at = old_ts
            db.commit()

            # Ensure both objects are loaded in the session identity map
            assert repo.get_balance(user_id) == 0
            _ = unrelated_user.email
            assert not inspect(unrelated_user).expired

            repo.add_credits(
                user_id=user_id,
                amount_microcredits=600,
                entry_type="grant",
                reference_id="fresh-1",
            )
            assert repo.get_balance(user_id) == 600
            # Unrelated ORM instance must NOT have been expired
            assert not inspect(unrelated_user).expired

            updated_account = repo.get_account(user_id)
            assert updated_account is not None
            updated_ts = updated_account.updated_at
            if updated_ts.tzinfo is None:
                updated_ts = updated_ts.replace(tzinfo=timezone.utc)
            assert updated_ts > old_ts

            repo.deduct_credits(
                user_id=user_id,
                amount_microcredits=150,
                entry_type="generation",
                reference_id="fresh-deduct-1",
            )
            assert repo.get_balance(user_id) == 450
            assert not inspect(unrelated_user).expired
            db.commit()
        finally:
            db.close()
    finally:
        engine.dispose()


# ---------------------------------------------------------------------------
# 3. Duplicate & Conflicting Ledger entry_id Protection
# ---------------------------------------------------------------------------


def test_repeated_same_entry_id_is_idempotent_without_double_increment(tmp_path: Path):
    factory, engine = _build_concurrent_sqlite_factory(tmp_path)
    user_id = "user-dup-seq"
    fixed_id = "grant-idempotent-001"
    try:
        db = factory()
        try:
            repo = CreditRepository(db)
            first = repo.add_credits(
                user_id=user_id,
                amount_microcredits=500,
                entry_type="subscription_release",
                reference_id="sub-1:cycle:0",
                description="Starter monthly credits",
                entry_id=fixed_id,
            )
            second = repo.add_credits(
                user_id=user_id,
                amount_microcredits=500,
                entry_type="subscription_release",
                reference_id="sub-1:cycle:0",
                description="Starter monthly credits",
                entry_id=fixed_id,
            )
            db.commit()

            assert first.id == second.id == fixed_id
            assert repo.get_balance(user_id) == 500
            assert len(repo.get_ledger(user_id)) == 1
        finally:
            db.close()
    finally:
        engine.dispose()


def test_concurrent_identical_entry_id_increments_balance_once(tmp_path: Path):
    factory, engine = _build_concurrent_sqlite_factory(tmp_path)
    user_id = "user-dup-concurrent"
    fixed_id = "grant-concurrent-idempotent-001"
    worker_count = 6
    barrier = threading.Barrier(worker_count)
    errors: list[Exception] = []
    returned_ids: list[str] = []

    try:
        seed_db = factory()
        try:
            CreditRepository(seed_db).create_account(user_id)
            seed_db.commit()
        finally:
            seed_db.close()

        def dup_worker():
            db = factory()
            try:
                repo = CreditRepository(db)
                barrier.wait()
                entry = repo.add_credits(
                    user_id=user_id,
                    amount_microcredits=400,
                    entry_type="subscription_release",
                    reference_id="sub-2:cycle:0",
                    description="Creator monthly credits",
                    entry_id=fixed_id,
                )
                db.commit()
                returned_ids.append(entry.id)
            except Exception as exc:
                db.rollback()
                errors.append(exc)
            finally:
                db.close()

        threads = [threading.Thread(target=dup_worker) for _ in range(worker_count)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert errors == []
        assert returned_ids == [fixed_id] * worker_count

        verify_db = factory()
        try:
            repo = CreditRepository(verify_db)
            assert repo.get_balance(user_id) == 400
            assert len(repo.get_ledger(user_id)) == 1
        finally:
            verify_db.close()
    finally:
        engine.dispose()


@pytest.mark.parametrize(
    "conflict_kwargs",
    [
        {"user_id": "user-other", "amount_microcredits": 500, "entry_type": "grant", "reference_id": "ref-1"},
        {"user_id": "user-conflict", "amount_microcredits": 999, "entry_type": "grant", "reference_id": "ref-1"},
        {"user_id": "user-conflict", "amount_microcredits": 500, "entry_type": "refund", "reference_id": "ref-1"},
        {"user_id": "user-conflict", "amount_microcredits": 500, "entry_type": "grant", "reference_id": "ref-2"},
    ],
)
def test_conflicting_duplicate_entry_id_raises_without_changing_balance(
    tmp_path: Path, conflict_kwargs: dict
):
    factory, engine = _build_concurrent_sqlite_factory(tmp_path)
    fixed_id = "conflict-entry-id-001"
    try:
        db = factory()
        try:
            repo = CreditRepository(db)
            repo.add_credits(
                user_id="user-conflict",
                amount_microcredits=500,
                entry_type="grant",
                reference_id="ref-1",
                entry_id=fixed_id,
            )
            db.commit()

            with pytest.raises(ValueError, match="Conflicting credit ledger entry"):
                repo.add_credits(entry_id=fixed_id, **conflict_kwargs)

            # Outer transaction remains usable after handled savepoint/conflict
            assert db.execute(text("SELECT 1")).scalar_one() == 1
            assert repo.get_balance("user-conflict") == 500
            assert repo.get_balance("user-other") == 0
            assert len(repo.get_ledger("user-conflict")) == 1
        finally:
            db.close()
    finally:
        engine.dispose()


def test_savepoint_integrity_error_recovery_does_not_poison_outer_transaction(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """Verify IntegrityError inside create_account() and add_credits() savepoints
    leaves the outer transaction healthy for subsequent DB work."""
    factory, engine = _build_concurrent_sqlite_factory(tmp_path)
    user_id = "user-savepoint-health"
    fixed_id = "savepoint-dup-001"

    try:
        # Pre-seed account and fixed_id in a separate committed transaction
        seed_db = factory()
        try:
            CreditRepository(seed_db).add_credits(
                user_id=user_id,
                amount_microcredits=300,
                entry_type="grant",
                reference_id="sp-ref",
                entry_id=fixed_id,
            )
            seed_db.commit()
        finally:
            seed_db.close()

        db = factory()
        try:
            repo = CreditRepository(db)
            # Force create_account() past its fast-path check to exercise savepoint IntegrityError
            real_get_account = repo.get_account
            first_call = {"done": False}

            def stale_first_get_account(uid: str):
                if not first_call["done"]:
                    first_call["done"] = True
                    return None
                return real_get_account(uid)

            monkeypatch.setattr(repo, "get_account", stale_first_get_account)
            recovered_account = repo.create_account(user_id)
            assert recovered_account.user_id == user_id
            monkeypatch.setattr(repo, "get_account", real_get_account)

            # Force add_credits() past its db.get() fast-path to exercise savepoint IntegrityError
            real_db_get = db.get
            first_get = {"done": False}

            def stale_first_db_get(entity, ident, *args, **kwargs):
                if entity is CreditLedgerEntryDB and ident == fixed_id and not first_get["done"]:
                    first_get["done"] = True
                    return None
                return real_db_get(entity, ident, *args, **kwargs)

            monkeypatch.setattr(db, "get", stale_first_db_get)
            recovered_entry = repo.add_credits(
                user_id=user_id,
                amount_microcredits=300,
                entry_type="grant",
                reference_id="sp-ref",
                entry_id=fixed_id,
            )
            assert recovered_entry.id == fixed_id
            monkeypatch.setattr(db, "get", real_db_get)

            # Outer transaction is still completely usable and can commit additional work
            repo.add_credits(
                user_id=user_id,
                amount_microcredits=100,
                entry_type="grant",
                reference_id="after-savepoint-recovery",
            )
            db.commit()

            assert repo.get_balance(user_id) == 400
            assert len(repo.get_ledger(user_id)) == 2
        finally:
            db.close()
    finally:
        engine.dispose()


def test_conflicting_duplicate_entry_id_via_savepoint_integrity_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """Exercise the savepoint IntegrityError recovery branch when a duplicate
    entry_id collides with conflicting immutable ledger data."""
    factory, engine = _build_concurrent_sqlite_factory(tmp_path)
    user_id = "user-sp-conflict"
    fixed_id = "savepoint-conflict-001"

    try:
        # Pre-seed the committed entry in an independent transaction
        seed_db = factory()
        try:
            CreditRepository(seed_db).add_credits(
                user_id=user_id,
                amount_microcredits=500,
                entry_type="grant",
                reference_id="ref-original",
                entry_id=fixed_id,
            )
            seed_db.commit()
        finally:
            seed_db.close()

        db = factory()
        try:
            repo = CreditRepository(db)

            # Force the initial fast-path db.get() lookup to miss so execution
            # proceeds into begin_nested() and hits the PK IntegrityError on flush().
            real_db_get = db.get
            fast_path_missed = {"done": False}

            def miss_initial_get(entity, ident, *args, **kwargs):
                if (
                    entity is CreditLedgerEntryDB
                    and ident == fixed_id
                    and not fast_path_missed["done"]
                ):
                    fast_path_missed["done"] = True
                    return None
                return real_db_get(entity, ident, *args, **kwargs)

            real_flush = db.flush
            integrity_error_seen = {"hit": False}

            def spy_flush(*args, **kwargs):
                try:
                    return real_flush(*args, **kwargs)
                except IntegrityError:
                    integrity_error_seen["hit"] = True
                    raise

            monkeypatch.setattr(db, "get", miss_initial_get)
            monkeypatch.setattr(db, "flush", spy_flush)

            with pytest.raises(ValueError, match="Conflicting credit ledger entry"):
                repo.add_credits(
                    user_id=user_id,
                    amount_microcredits=999,
                    entry_type="grant",
                    reference_id="ref-original",
                    entry_id=fixed_id,
                )

            monkeypatch.setattr(db, "get", real_db_get)
            monkeypatch.setattr(db, "flush", real_flush)

            assert fast_path_missed["done"] is True
            assert integrity_error_seen["hit"] is True
            assert repo.get_balance(user_id) == 500
            assert len(repo.get_ledger(user_id)) == 1

            # Outer transaction remains usable and can commit subsequent work
            repo.add_credits(
                user_id=user_id,
                amount_microcredits=100,
                entry_type="grant",
                reference_id="ref-after-sp-conflict",
            )
            db.commit()
        finally:
            db.close()

        verify_db = factory()
        try:
            repo = CreditRepository(verify_db)
            assert repo.get_balance(user_id) == 600
            ledger = repo.get_ledger(user_id)
            assert len(ledger) == 2
            assert sum(e.amount_microcredits for e in ledger) == 600
        finally:
            verify_db.close()
    finally:
        engine.dispose()


def test_internal_savepoint_rolls_back_ledger_when_balance_update_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """Force the balance UPDATE inside add_credits() to fail after the ledger
    INSERT has been flushed, verifying savepoint rollback and outer tx health."""
    factory, engine = _build_concurrent_sqlite_factory(tmp_path)
    user_id = "user-update-fail"
    failed_entry_id = "failed-update-entry-001"

    try:
        seed_db = factory()
        try:
            CreditRepository(seed_db).add_credits(
                user_id=user_id,
                amount_microcredits=500,
                entry_type="grant",
                reference_id="ref-seed",
            )
            seed_db.commit()
        finally:
            seed_db.close()

        db = factory()
        try:
            repo = CreditRepository(db)
            real_execute = db.execute
            hook_state = {
                "update_intercepted": False,
                "ledger_flushed_before_update": False,
            }

            class _ZeroRowResult:
                rowcount = 0

            def fail_balance_update(statement, *args, **kwargs):
                sql_text = str(statement)
                if (
                    "UPDATE user_credit_accounts" in sql_text
                    and not hook_state["update_intercepted"]
                ):
                    # Confirm the ledger INSERT was already flushed inside the savepoint
                    flushed_count = real_execute(
                        select(func.count())
                        .select_from(CreditLedgerEntryDB)
                        .where(CreditLedgerEntryDB.id == failed_entry_id)
                    ).scalar_one()
                    hook_state["ledger_flushed_before_update"] = flushed_count == 1
                    hook_state["update_intercepted"] = True
                    return _ZeroRowResult()
                return real_execute(statement, *args, **kwargs)

            monkeypatch.setattr(db, "execute", fail_balance_update)

            with pytest.raises(
                RuntimeError, match="Expected to update one credit account"
            ):
                repo.add_credits(
                    user_id=user_id,
                    amount_microcredits=250,
                    entry_type="grant",
                    reference_id="ref-fail-update",
                    entry_id=failed_entry_id,
                )

            monkeypatch.setattr(db, "execute", real_execute)

            assert hook_state["update_intercepted"] is True
            assert hook_state["ledger_flushed_before_update"] is True
            assert db.get(CreditLedgerEntryDB, failed_entry_id) is None
            assert repo.get_balance(user_id) == 500
            assert len(repo.get_ledger(user_id)) == 1

            # Outer transaction remains usable and commits clean subsequent work
            repo.add_credits(
                user_id=user_id,
                amount_microcredits=50,
                entry_type="grant",
                reference_id="ref-after-update-fail",
            )
            db.commit()
        finally:
            db.close()

        verify_db = factory()
        try:
            repo = CreditRepository(verify_db)
            assert repo.get_balance(user_id) == 550
            assert verify_db.get(CreditLedgerEntryDB, failed_entry_id) is None
            ledger = repo.get_ledger(user_id)
            assert len(ledger) == 2
            assert sum(e.amount_microcredits for e in ledger) == 550
        finally:
            verify_db.close()
    finally:
        engine.dispose()
