"""Isolated tests for WelcomeBonusTombstoneDB anti-abuse wiring.

All tests execute strictly against disposable SQLite databases under ``tmp_path``.
"""

from __future__ import annotations

from pathlib import Path
import sqlite3
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker

from backend.api.auth_routes import _handle_oauth_auth, register
from backend.api.auth_schemas import RegisterRequest
from backend.auth.jwt import decode_access_token
from backend.auth.oauth import VerifiedOAuthUser
from backend.auth.password import hash_password
from backend.config import settings
from backend.database.connection import Base
from backend.database.models import (
    CreditLedgerEntryDB,
    UserDB,
    WelcomeBonusTombstoneDB,
)
from backend.database.repository import CreditRepository
from backend.database.user_repository import UserRepository
from backend.services.account_deletion_service import AccountDeletionService
from backend.services.welcome_bonus_tombstone import (
    compute_email_hmac,
    compute_oauth_hmac,
    record_welcome_bonus_tombstones,
)


def _build_sqlite_factory(tmp_path: Path, name: str = "tombstone.db"):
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


def test_password_delete_and_reregister_blocks_repeat_welcome_bonus(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """A password user who claims a welcome bonus, deletes their account, and
    re-registers with the same email (even different casing) gets 0 bonus."""
    factory, engine = _build_sqlite_factory(tmp_path, "tb_password.db")
    monkeypatch.setattr(settings, "WELCOME_CREDITS_MICROCREDITS", 10_000)
    email = f"harvest-{uuid4().hex[:8]}@example.com"
    password = "StrongPassword123!"

    try:
        db = factory()
        try:
            first = register(RegisterRequest(email=email, password=password), db=db)
            assert CreditRepository(db).get_balance(first.id) == 10_000

            # Tombstone stored as HMAC (never raw email)
            tombstone = db.scalar(
                select(WelcomeBonusTombstoneDB).where(
                    WelcomeBonusTombstoneDB.identity_hmac == compute_email_hmac(email)
                )
            )
            assert tombstone is not None
            assert tombstone.identity_type == "email"
            assert email not in tombstone.identity_hmac

            user_obj = db.get(UserDB, first.id)
            assert user_obj is not None
            AccountDeletionService(db).delete_account(user=user_obj, password=password)

            # Re-register with the same email (different case)
            second = register(
                RegisterRequest(email=email.upper(), password=password), db=db
            )
            assert second.id != first.id
            assert CreditRepository(db).get_balance(second.id) == 0
            assert len(CreditRepository(db).get_ledger(second.id)) == 0
        finally:
            db.close()
    finally:
        engine.dispose()


def test_oauth_delete_and_reregister_blocks_repeat_welcome_bonus(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """An OAuth user who deletes their account and signs up again with the same
    provider_user_id (even with a different email) must not receive a second bonus."""
    factory, engine = _build_sqlite_factory(tmp_path, "tb_oauth.db")
    monkeypatch.setattr(settings, "WELCOME_CREDITS_MICROCREDITS", 10_000)
    sub = f"google-sub-{uuid4().hex[:8]}"
    email1 = f"oauth1-{uuid4().hex[:8]}@example.com"
    email2 = f"oauth2-{uuid4().hex[:8]}@example.com"

    try:
        db = factory()
        try:
            res1 = _handle_oauth_auth(
                VerifiedOAuthUser(
                    provider="google",
                    provider_user_id=sub,
                    email=email1,
                    email_verified=True,
                    raw_claims={},
                ),
                db=db,
            )
            user1_id = decode_access_token(res1.access_token)["sub"]
            assert CreditRepository(db).get_balance(user1_id) == 10_000

            user1 = db.get(UserDB, user1_id)
            assert user1 is not None
            AccountDeletionService(db).delete_account(
                user=user1, confirmation_phrase="DELETE MY ACCOUNT"
            )

            # Re-register with the same Google sub but a different email
            res2 = _handle_oauth_auth(
                VerifiedOAuthUser(
                    provider="google",
                    provider_user_id=sub,
                    email=email2,
                    email_verified=True,
                    raw_claims={},
                ),
                db=db,
            )
            user2_id = decode_access_token(res2.access_token)["sub"]
            assert user2_id != user1_id
            assert CreditRepository(db).get_balance(user2_id) == 0
            assert len(CreditRepository(db).get_ledger(user2_id)) == 0
        finally:
            db.close()
    finally:
        engine.dispose()


def test_legacy_user_deletion_records_tombstone_and_blocks_reregister_bonus(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """A legacy user who received a welcome bonus before tombstones existed
    gets a tombstone recorded during account deletion."""
    factory, engine = _build_sqlite_factory(tmp_path, "tb_legacy.db")
    monkeypatch.setattr(settings, "WELCOME_CREDITS_MICROCREDITS", 10_000)
    email = f"legacy-{uuid4().hex[:8]}@example.com"
    password = "LegacyPassword123!"

    try:
        db = factory()
        try:
            user_id = str(uuid4())
            user = UserRepository(db).create(
                user_id=user_id,
                email=email,
                password_hash=hash_password(password),
                is_active=True,
            )
            CreditRepository(db).add_credits(
                user_id=user_id,
                amount_microcredits=10_000,
                entry_type="welcome_bonus",
                reference_id=f"welcome_{user_id}",
            )
            db.commit()

            # Confirm no tombstone exists yet
            assert db.scalar(select(WelcomeBonusTombstoneDB)) is None

            AccountDeletionService(db).delete_account(user=user, password=password)

            # Deletion recorded the email tombstone before anonymizing PII
            assert (
                db.scalar(
                    select(WelcomeBonusTombstoneDB).where(
                        WelcomeBonusTombstoneDB.identity_hmac
                        == compute_email_hmac(email)
                    )
                )
                is not None
            )

            rereg = register(RegisterRequest(email=email, password=password), db=db)
            assert CreditRepository(db).get_balance(rereg.id) == 0
        finally:
            db.close()
    finally:
        engine.dispose()


def test_unbonused_user_deletion_does_not_block_future_welcome_bonus(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """A user who registered when WELCOME_CREDITS_MICROCREDITS == 0 and deleted
    their account did not claim a welcome bonus, so no tombstone is written."""
    factory, engine = _build_sqlite_factory(tmp_path, "tb_unbonused.db")
    email = f"zero-{uuid4().hex[:8]}@example.com"
    password = "ZeroPassword123!"

    try:
        db = factory()
        try:
            monkeypatch.setattr(settings, "WELCOME_CREDITS_MICROCREDITS", 0)
            first = register(RegisterRequest(email=email, password=password), db=db)
            assert CreditRepository(db).get_balance(first.id) == 0

            user1 = db.get(UserDB, first.id)
            assert user1 is not None
            AccountDeletionService(db).delete_account(user=user1, password=password)
            assert db.scalar(select(WelcomeBonusTombstoneDB)) is None

            # Later welcome bonus is enabled -> eligible
            monkeypatch.setattr(settings, "WELCOME_CREDITS_MICROCREDITS", 10_000)
            second = register(RegisterRequest(email=email, password=password), db=db)
            assert CreditRepository(db).get_balance(second.id) == 10_000
        finally:
            db.close()
    finally:
        engine.dispose()


def test_duplicate_tombstone_recording_is_idempotent(tmp_path: Path):
    """Repeated tombstone recording for identical email and OAuth identities
    does not raise IntegrityError or duplicate rows."""
    factory, engine = _build_sqlite_factory(tmp_path, "tb_dup.db")
    email = "dup@example.com"
    oauth = [("google", "sub-dup-1")]

    try:
        db = factory()
        try:
            record_welcome_bonus_tombstones(db, email=email, oauth_identities=oauth)
            record_welcome_bonus_tombstones(db, email=email, oauth_identities=oauth)
            db.commit()

            rows = list(db.scalars(select(WelcomeBonusTombstoneDB)).all())
            assert len(rows) == 2
            hashes = {r.identity_hmac for r in rows}
            assert hashes == {
                compute_email_hmac(email),
                compute_oauth_hmac("google", "sub-dup-1"),
            }
        finally:
            db.close()
    finally:
        engine.dispose()
