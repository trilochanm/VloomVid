"""Isolated tests for the Phase 1A portable Alembic migration foundation.

All tests execute strictly against disposable SQLite databases created under
pytest's ``tmp_path``. A mandatory path guard rejects any attempt to connect
to ``video_generator.db``, ``video_generator_dev.db``, anything under
``backups/``, or any non-temporary path.

Note: Static PostgreSQL dialect compilation checks included in this file
verify generated SQL syntax/expressions only and are NOT a substitute for
live PostgreSQL 16 runtime integration testing.
"""

from __future__ import annotations

from datetime import datetime, timezone
import os
from pathlib import Path
import sqlite3

from alembic import command, op
from alembic.config import Config
from alembic.script import ScriptDirectory
from alembic.util.exc import CommandError
import pytest
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import DatabaseError, IntegrityError
from sqlalchemy.schema import CreateTable

from backend.config import settings
from backend.database.models import Base


REPO_ROOT = Path(__file__).resolve().parent.parent
ALEMBIC_INI = REPO_ROOT / "alembic.ini"
PROTECTED_DB_PATHS = {
    (REPO_ROOT / "video_generator.db").resolve(),
    (REPO_ROOT / "video_generator_dev.db").resolve(),
}
PROTECTED_BACKUP_DIR = (REPO_ROOT / "backups").resolve()

BASELINE_REVISION = "0000_create_initial_users_and_video_jobs"
HEAD_REVISION = "e4f8c1d2a9b0"
EXPECTED_LINEAR_CHAIN = [
    "0000_create_initial_users_and_video_jobs",
    "d6a56fea1445",
    "3e4c037f9bc4",
    "5ea25d977cfb",
    "06a218c8d79a",
    "2d8a53944451",
    "f3de164351d3",
    "785f0353a08a",
    "04272198d866",
    "8c51b4d097e2",
    "c7248c02a221",
    "e819b5d1a49f",
    "3e8f1b2c4a5d",
    "4f9a2b3c5e6d",
    "a7c92d4e5f10",
    "b6c1e84a7f20",
    "c42b7a9d1e6f",
    "e4f8c1d2a9b0",
]


def _assert_isolated_temp_db(db_path: Path, tmp_path: Path, expected_url: str) -> None:
    """Fail immediately if the target DB path is not strictly inside tmp_path."""
    resolved = db_path.resolve()
    tmp_root = tmp_path.resolve()

    if not resolved.is_relative_to(tmp_root):
        raise AssertionError(
            f"Refusing non-temporary database path: {resolved} (tmp_root={tmp_root})"
        )
    if resolved in PROTECTED_DB_PATHS:
        raise AssertionError(f"Refusing protected project database path: {resolved}")
    if resolved.is_relative_to(PROTECTED_BACKUP_DIR):
        raise AssertionError(f"Refusing protected backup path: {resolved}")
    if resolved.parent == REPO_ROOT.resolve():
        raise AssertionError(f"Refusing repository-root database path: {resolved}")

    canonical_url = f"sqlite:///{resolved.as_posix()}"
    if expected_url != canonical_url:
        raise AssertionError(
            f"Effective URL mismatch: expected {canonical_url}, got {expected_url}"
        )


def _make_sqlite_engine(db_path: Path, tmp_path: Path, *, foreign_keys: bool = True) -> sa.Engine:
    db_url = f"sqlite:///{db_path.resolve().as_posix()}"
    _assert_isolated_temp_db(db_path, tmp_path, db_url)
    engine = sa.create_engine(db_url, future=True)
    if foreign_keys:
        @sa.event.listens_for(engine, "connect")
        def _enable_sqlite_fks(dbapi_conn, _connection_record):
            if isinstance(dbapi_conn, sqlite3.Connection):
                cursor = dbapi_conn.cursor()
                cursor.execute("PRAGMA foreign_keys=ON")
                cursor.close()
    return engine


class IsolatedAlembicRunner:
    """Runs Alembic commands strictly against a verified tmp_path SQLite DB."""

    def __init__(self, db_path: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        self.db_path = db_path.resolve()
        self.tmp_path = tmp_path.resolve()
        self.db_url = f"sqlite:///{self.db_path.as_posix()}"
        self.monkeypatch = monkeypatch
        _assert_isolated_temp_db(self.db_path, self.tmp_path, self.db_url)

        self.monkeypatch.setenv("DATABASE_URL", self.db_url)
        self.monkeypatch.setattr(settings, "DATABASE_URL", self.db_url)

        self.cfg = Config(str(ALEMBIC_INI))
        self.cfg.set_main_option("sqlalchemy.url", self.db_url)

    def _guard(self) -> None:
        _assert_isolated_temp_db(self.db_path, self.tmp_path, self.db_url)
        assert os.environ.get("DATABASE_URL") == self.db_url
        assert settings.DATABASE_URL == self.db_url
        assert self.cfg.get_main_option("sqlalchemy.url") == self.db_url

    def upgrade(self, revision: str = "head") -> None:
        self._guard()
        command.upgrade(self.cfg, revision)

    def downgrade(self, revision: str) -> None:
        self._guard()
        command.downgrade(self.cfg, revision)

    def stamp(self, revision: str) -> None:
        self._guard()
        command.stamp(self.cfg, revision)

    def engine(self, *, foreign_keys: bool = True) -> sa.Engine:
        self._guard()
        return _make_sqlite_engine(self.db_path, self.tmp_path, foreign_keys=foreign_keys)

    def current_revision(self) -> str | None:
        eng = self.engine()
        try:
            with eng.connect() as conn:
                inspector = sa.inspect(conn)
                if "alembic_version" not in inspector.get_table_names():
                    return None
                rows = conn.execute(sa.text("SELECT version_num FROM alembic_version")).scalars().all()
                assert len(rows) <= 1
                return rows[0] if rows else None
        finally:
            eng.dispose()


def _create_exact_baseline_tables(engine: sa.Engine) -> None:
    """Create the exact pre-d6a56fea1445 foundational schema without Alembic."""
    metadata = sa.MetaData()
    sa.Table(
        "users",
        metadata,
        sa.Column("id", sa.String(100), primary_key=True, nullable=False),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Index("ix_users_email", "email", unique=True),
    )
    sa.Table(
        "video_jobs",
        metadata,
        sa.Column("id", sa.String(100), primary_key=True, nullable=False),
        sa.Column("prompt", sa.Text(), nullable=False),
        sa.Column("provider", sa.String(100), nullable=False),
        sa.Column("model", sa.String(200), nullable=False),
        sa.Column("status", sa.String(50), nullable=False, server_default="queued"),
        sa.Column("output_path", sa.Text(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )
    metadata.create_all(bind=engine)


def _seed_plans_and_v1_prices(engine: sa.Engine) -> None:
    """Seed canonical 4 plans and b6c1e84a7f20 v1 prices for catalogue tests."""
    now = datetime.now(timezone.utc)
    plans_tbl = sa.table(
        "plans",
        sa.column("id", sa.String(100)),
        sa.column("name", sa.String(100)),
        sa.column("monthly_credits", sa.Integer()),
        sa.column("price_cents", sa.Integer()),
        sa.column("is_active", sa.Boolean()),
        sa.column("created_at", sa.DateTime(timezone=True)),
    )
    prices_tbl = sa.table(
        "plan_prices",
        sa.column("id", sa.String(100)),
        sa.column("plan_id", sa.String(100)),
        sa.column("billing_interval", sa.String(20)),
        sa.column("amount_cents", sa.Integer()),
        sa.column("currency", sa.String(3)),
        sa.column("monthly_credit_release", sa.Integer()),
        sa.column("is_active", sa.Boolean()),
        sa.column("version", sa.Integer()),
        sa.column("created_at", sa.DateTime(timezone=True)),
        sa.column("updated_at", sa.DateTime(timezone=True)),
    )
    with engine.begin() as conn:
        conn.execute(
            plans_tbl.insert(),
            [
                {"id": "free", "name": "Free", "monthly_credits": 100, "price_cents": 0, "is_active": True, "created_at": now},
                {"id": "starter", "name": "Starter", "monthly_credits": 499, "price_cents": 499, "is_active": True, "created_at": now},
                {"id": "creator", "name": "Creator", "monthly_credits": 1099, "price_cents": 1099, "is_active": True, "created_at": now},
                {"id": "pro", "name": "Pro", "monthly_credits": 1999, "price_cents": 1999, "is_active": True, "created_at": now},
            ],
        )
        conn.execute(
            prices_tbl.insert(),
            [
                {"id": "starter:monthly:v1", "plan_id": "starter", "billing_interval": "monthly", "amount_cents": 499, "currency": "USD", "monthly_credit_release": 499, "is_active": True, "version": 1, "created_at": now, "updated_at": now},
                {"id": "starter:annual:v1", "plan_id": "starter", "billing_interval": "annual", "amount_cents": 4790, "currency": "USD", "monthly_credit_release": 399, "is_active": True, "version": 1, "created_at": now, "updated_at": now},
                {"id": "creator:monthly:v1", "plan_id": "creator", "billing_interval": "monthly", "amount_cents": 1099, "currency": "USD", "monthly_credit_release": 1099, "is_active": True, "version": 1, "created_at": now, "updated_at": now},
                {"id": "creator:annual:v1", "plan_id": "creator", "billing_interval": "annual", "amount_cents": 10550, "currency": "USD", "monthly_credit_release": 879, "is_active": True, "version": 1, "created_at": now, "updated_at": now},
                {"id": "pro:monthly:v1", "plan_id": "pro", "billing_interval": "monthly", "amount_cents": 1999, "currency": "USD", "monthly_credit_release": 1999, "is_active": True, "version": 1, "created_at": now, "updated_at": now},
                {"id": "pro:annual:v1", "plan_id": "pro", "billing_interval": "annual", "amount_cents": 19190, "currency": "USD", "monthly_credit_release": 1599, "is_active": True, "version": 1, "created_at": now, "updated_at": now},
            ],
        )


# ---------------------------------------------------------------------------
# 1. Path Guard & Revision Graph Integrity
# ---------------------------------------------------------------------------


def test_isolation_path_guard_rejects_protected_databases(tmp_path: Path):
    for protected in (
        REPO_ROOT / "video_generator.db",
        REPO_ROOT / "video_generator_dev.db",
        REPO_ROOT / "backups" / "video_generator_dev_pre_billing_v1_20261121.db",
        REPO_ROOT / "stray_root.db",
    ):
        with pytest.raises(AssertionError):
            _assert_isolated_temp_db(
                protected,
                tmp_path,
                f"sqlite:///{protected.resolve().as_posix()}",
            )


def test_alembic_revision_graph_is_linear_and_complete():
    cfg = Config(str(ALEMBIC_INI))
    script = ScriptDirectory.from_config(cfg)

    heads = script.get_heads()
    bases = script.get_bases()
    assert heads == [HEAD_REVISION]
    assert bases == [BASELINE_REVISION]

    revisions_head_to_base = [rev.revision for rev in script.walk_revisions("base", "head")]
    revisions_base_to_head = list(reversed(revisions_head_to_base))
    assert revisions_base_to_head == EXPECTED_LINEAR_CHAIN
    assert len(revisions_base_to_head) == len(set(revisions_base_to_head)) == len(EXPECTED_LINEAR_CHAIN)

    d6_rev = script.get_revision("d6a56fea1445")
    assert d6_rev is not None
    assert d6_rev.down_revision == BASELINE_REVISION


# ---------------------------------------------------------------------------
# 2. Fresh Installation & ORM Parity
# ---------------------------------------------------------------------------


def test_fresh_installation_upgrades_to_head_and_matches_orm_tables(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    runner = IsolatedAlembicRunner(tmp_path / "fresh.db", tmp_path, monkeypatch)
    runner.upgrade("head")
    assert runner.current_revision() == HEAD_REVISION

    # Idempotent re-run at head
    runner.upgrade("head")
    assert runner.current_revision() == HEAD_REVISION

    eng = runner.engine()
    try:
        inspector = sa.inspect(eng)
        actual_tables = set(inspector.get_table_names()) - {"alembic_version"}
        expected_tables = set(Base.metadata.tables.keys())
        assert expected_tables.issubset(actual_tables)

        for table_name, orm_table in Base.metadata.tables.items():
            actual_cols = {c["name"] for c in inspector.get_columns(table_name)}
            expected_cols = {c.name for c in orm_table.columns}
            assert expected_cols == actual_cols, (
                f"Column mismatch on table '{table_name}': "
                f"missing={expected_cols - actual_cols}, extra={actual_cols - expected_cols}"
            )
    finally:
        eng.dispose()


# ---------------------------------------------------------------------------
# 3. Baseline Validation (0000_create_initial_users_and_video_jobs)
# ---------------------------------------------------------------------------


def test_baseline_validates_exact_preexisting_schema_without_recreating(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    db_path = tmp_path / "exact_baseline.db"
    eng = _make_sqlite_engine(db_path, tmp_path)
    now = datetime.now(timezone.utc)
    try:
        _create_exact_baseline_tables(eng)
        with eng.begin() as conn:
            conn.execute(
                sa.text(
                    "INSERT INTO users (id, email, password_hash, is_active, created_at, updated_at) "
                    "VALUES (:id, :email, :pw, :active, :created, :updated)"
                ),
                {
                    "id": "usr_existing_1",
                    "email": "existing@example.com",
                    "pw": "hashed_secret",
                    "active": True,
                    "created": now,
                    "updated": now,
                },
            )
    finally:
        eng.dispose()

    runner = IsolatedAlembicRunner(db_path, tmp_path, monkeypatch)
    runner.upgrade("head")
    assert runner.current_revision() == HEAD_REVISION

    # Verify pre-existing user row was preserved (tables were not dropped/recreated)
    eng = runner.engine()
    try:
        with eng.connect() as conn:
            row = conn.execute(
                sa.text("SELECT id, email, account_status FROM users WHERE id = 'usr_existing_1'")
            ).mappings().one()
            assert row["email"] == "existing@example.com"
            assert row["account_status"] == "active"
    finally:
        eng.dispose()


def test_baseline_fails_when_only_users_exists(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    db_path = tmp_path / "only_users.db"
    eng = _make_sqlite_engine(db_path, tmp_path)
    try:
        with eng.begin() as conn:
            conn.execute(sa.text("CREATE TABLE users (id VARCHAR(100) PRIMARY KEY)"))
    finally:
        eng.dispose()

    runner = IsolatedAlembicRunner(db_path, tmp_path, monkeypatch)
    with pytest.raises(RuntimeError, match="video_jobs"):
        runner.upgrade("head")


def test_baseline_fails_when_only_video_jobs_exists(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    db_path = tmp_path / "only_video_jobs.db"
    eng = _make_sqlite_engine(db_path, tmp_path)
    try:
        with eng.begin() as conn:
            conn.execute(sa.text("CREATE TABLE video_jobs (id VARCHAR(100) PRIMARY KEY)"))
    finally:
        eng.dispose()

    runner = IsolatedAlembicRunner(db_path, tmp_path, monkeypatch)
    with pytest.raises(RuntimeError, match="users"):
        runner.upgrade("head")


def test_baseline_fails_when_required_column_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    db_path = tmp_path / "missing_col.db"
    eng = _make_sqlite_engine(db_path, tmp_path)
    try:
        _create_exact_baseline_tables(eng)
        with eng.begin() as conn:
            conn.execute(sa.text("DROP TABLE users"))
            conn.execute(
                sa.text(
                    "CREATE TABLE users ("
                    "id VARCHAR(100) PRIMARY KEY NOT NULL, "
                    "email VARCHAR(320) NOT NULL UNIQUE, "
                    "is_active BOOLEAN NOT NULL, "
                    "created_at DATETIME NOT NULL, "
                    "updated_at DATETIME NOT NULL)"
                )
            )
    finally:
        eng.dispose()

    runner = IsolatedAlembicRunner(db_path, tmp_path, monkeypatch)
    with pytest.raises(RuntimeError, match="password_hash"):
        runner.upgrade("head")


def test_baseline_fails_when_column_type_or_nullability_incompatible(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    # Case 1: incompatible nullability (password_hash nullable in baseline)
    db_path_null = tmp_path / "bad_nullability.db"
    eng = _make_sqlite_engine(db_path_null, tmp_path)
    try:
        _create_exact_baseline_tables(eng)
        with eng.begin() as conn:
            conn.execute(sa.text("DROP TABLE users"))
            conn.execute(
                sa.text(
                    "CREATE TABLE users ("
                    "id VARCHAR(100) PRIMARY KEY NOT NULL, "
                    "email VARCHAR(320) NOT NULL UNIQUE, "
                    "password_hash VARCHAR(255) NULL, "
                    "is_active BOOLEAN NOT NULL, "
                    "created_at DATETIME NOT NULL, "
                    "updated_at DATETIME NOT NULL)"
                )
            )
    finally:
        eng.dispose()

    runner_null = IsolatedAlembicRunner(db_path_null, tmp_path, monkeypatch)
    with pytest.raises(RuntimeError, match="nullable"):
        runner_null.upgrade("head")

    # Case 2: incompatible type (is_active INTEGER instead of BOOLEAN)
    db_path_type = tmp_path / "bad_type.db"
    eng = _make_sqlite_engine(db_path_type, tmp_path)
    try:
        _create_exact_baseline_tables(eng)
        with eng.begin() as conn:
            conn.execute(sa.text("DROP TABLE users"))
            conn.execute(
                sa.text(
                    "CREATE TABLE users ("
                    "id VARCHAR(100) PRIMARY KEY NOT NULL, "
                    "email VARCHAR(320) NOT NULL UNIQUE, "
                    "password_hash VARCHAR(255) NOT NULL, "
                    "is_active INTEGER NOT NULL, "
                    "created_at DATETIME NOT NULL, "
                    "updated_at DATETIME NOT NULL)"
                )
            )
    finally:
        eng.dispose()

    runner_type = IsolatedAlembicRunner(db_path_type, tmp_path, monkeypatch)
    with pytest.raises(RuntimeError, match="type family"):
        runner_type.upgrade("head")


def test_baseline_fails_when_unique_email_constraint_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    db_path = tmp_path / "missing_unique_email.db"
    eng = _make_sqlite_engine(db_path, tmp_path)
    try:
        _create_exact_baseline_tables(eng)
        with eng.begin() as conn:
            conn.execute(sa.text("DROP INDEX ix_users_email"))
    finally:
        eng.dispose()

    runner = IsolatedAlembicRunner(db_path, tmp_path, monkeypatch)
    with pytest.raises(RuntimeError, match="unique"):
        runner.upgrade("head")


def test_baseline_fails_on_untracked_modern_init_db_schema(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    db_path = tmp_path / "modern_untracked.db"
    eng = _make_sqlite_engine(db_path, tmp_path)
    try:
        Base.metadata.create_all(bind=eng)
    finally:
        eng.dispose()

    runner = IsolatedAlembicRunner(db_path, tmp_path, monkeypatch)
    with pytest.raises(RuntimeError, match="adoption procedure"):
        runner.upgrade("head")


def test_d6a56fea1445_fails_safely_on_unowned_video_jobs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.delenv("LEGACY_USER_EMAIL", raising=False)
    runner = IsolatedAlembicRunner(tmp_path / "unowned_jobs.db", tmp_path, monkeypatch)
    runner.upgrade(BASELINE_REVISION)

    eng = runner.engine()
    try:
        with eng.begin() as conn:
            conn.execute(
                sa.text(
                    "INSERT INTO video_jobs (id, prompt, provider, model, status, created_at) "
                    "VALUES ('job_orphan', 'hello', 'veo', 'veo-2', 'queued', :now)"
                ),
                {"now": datetime.now(timezone.utc)},
            )
    finally:
        eng.dispose()

    with pytest.raises(RuntimeError, match="LEGACY_USER_EMAIL"):
        runner.upgrade("d6a56fea1445")

    assert runner.current_revision() == BASELINE_REVISION
    eng = runner.engine()
    try:
        inspector = sa.inspect(eng)
        cols = {c["name"] for c in inspector.get_columns("video_jobs")}
        indexes = {i["name"] for i in inspector.get_indexes("video_jobs")}
        assert "user_id" not in cols
        assert "ix_video_jobs_user_id" not in indexes
        with eng.connect() as conn:
            row = conn.execute(
                sa.text("SELECT id, prompt FROM video_jobs WHERE id = 'job_orphan'")
            ).mappings().one()
            assert row["prompt"] == "hello"
    finally:
        eng.dispose()


# ---------------------------------------------------------------------------
# 4. Historical Migration Compatibility
# ---------------------------------------------------------------------------


def test_historical_upgrade_from_d6a56fea1445_preserves_data(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    runner = IsolatedAlembicRunner(tmp_path / "from_d6.db", tmp_path, monkeypatch)
    runner.upgrade("d6a56fea1445")
    assert runner.current_revision() == "d6a56fea1445"

    now = datetime.now(timezone.utc)
    eng = runner.engine()
    try:
        with eng.begin() as conn:
            conn.execute(
                sa.text(
                    "INSERT INTO users (id, email, password_hash, is_active, created_at, updated_at) "
                    "VALUES ('u1', 'u1@example.com', 'hash1', 1, :now, :now)"
                ),
                {"now": now},
            )
            conn.execute(
                sa.text(
                    "INSERT INTO video_jobs (id, user_id, prompt, provider, model, status, created_at) "
                    "VALUES ('j1', 'u1', 'sunset', 'veo', 'veo-2', 'queued', :now)"
                ),
                {"now": now},
            )
    finally:
        eng.dispose()

    runner.upgrade("head")
    assert runner.current_revision() == HEAD_REVISION

    eng = runner.engine()
    try:
        with eng.connect() as conn:
            job = conn.execute(
                sa.text("SELECT id, user_id, duration_seconds FROM video_jobs WHERE id = 'j1'")
            ).mappings().one()
            assert job["user_id"] == "u1"
            assert job["duration_seconds"] == 10
    finally:
        eng.dispose()


def test_historical_upgrade_from_intermediate_revision_e819b5d1a49f_boolean_backfill(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    runner = IsolatedAlembicRunner(tmp_path / "from_e819.db", tmp_path, monkeypatch)
    runner.upgrade("e819b5d1a49f")

    now = datetime.now(timezone.utc)
    eng = runner.engine()
    try:
        with eng.begin() as conn:
            conn.execute(
                sa.text(
                    "INSERT INTO users (id, email, password_hash, is_active, created_at, updated_at) "
                    "VALUES "
                    "('u_active', 'active@example.com', 'pw1', 1, :now, :now), "
                    "('u_inactive', 'inactive@example.com', 'pw2', 0, :now, :now), "
                    "('u_deleted', 'deleted_abc@deleted.local', NULL, 0, :now, :now)"
                ),
                {"now": now},
            )
    finally:
        eng.dispose()

    runner.upgrade("head")
    assert runner.current_revision() == HEAD_REVISION

    eng = runner.engine()
    try:
        with eng.connect() as conn:
            statuses = dict(
                conn.execute(sa.text("SELECT id, account_status FROM users")).all()
            )
            assert statuses == {
                "u_active": "active",
                "u_inactive": "deactivated",
                "u_deleted": "deleted",
            }
    finally:
        eng.dispose()


def test_database_already_at_head_is_noop_without_restamping(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    runner = IsolatedAlembicRunner(tmp_path / "at_head.db", tmp_path, monkeypatch)
    runner.upgrade("head")
    assert runner.current_revision() == HEAD_REVISION

    now = datetime.now(timezone.utc)
    eng = runner.engine()
    try:
        with eng.begin() as conn:
            conn.execute(
                sa.text(
                    "INSERT INTO users (id, email, password_hash, is_active, role, account_status, auth_token_version, created_at, updated_at) "
                    "VALUES ('u_head', 'head@example.com', 'pw', 1, 'customer', 'active', 0, :now, :now)"
                ),
                {"now": now},
            )
    finally:
        eng.dispose()

    runner.upgrade("head")
    assert runner.current_revision() == HEAD_REVISION

    eng = runner.engine()
    try:
        with eng.connect() as conn:
            count = conn.execute(sa.text("SELECT COUNT(*) FROM users WHERE id = 'u_head'")).scalar_one()
            assert count == 1
    finally:
        eng.dispose()


def test_unknown_revision_in_alembic_version_fails_cleanly(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    runner = IsolatedAlembicRunner(tmp_path / "unknown_rev.db", tmp_path, monkeypatch)
    eng = runner.engine()
    try:
        with eng.begin() as conn:
            conn.execute(sa.text("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)"))
            conn.execute(sa.text("INSERT INTO alembic_version (version_num) VALUES ('unknown_rev_999')"))
    finally:
        eng.dispose()

    with pytest.raises(CommandError):
        runner.upgrade("head")


# ---------------------------------------------------------------------------
# 5. Catalogue Behavior (c42b7a9d1e6f)
# ---------------------------------------------------------------------------


def test_c42b7a9d1e6f_empty_catalog_is_safe_noop_on_upgrade_and_downgrade(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    runner = IsolatedAlembicRunner(tmp_path / "empty_cat.db", tmp_path, monkeypatch)
    runner.upgrade("b6c1e84a7f20")
    runner.upgrade("c42b7a9d1e6f")
    assert runner.current_revision() == "c42b7a9d1e6f"

    runner.downgrade("b6c1e84a7f20")
    assert runner.current_revision() == "b6c1e84a7f20"


def test_c42b7a9d1e6f_populated_catalog_updates_annual_and_preserves_inactive_v1(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    runner = IsolatedAlembicRunner(tmp_path / "pop_cat.db", tmp_path, monkeypatch)
    runner.upgrade("b6c1e84a7f20")

    eng = runner.engine()
    try:
        _seed_plans_and_v1_prices(eng)
    finally:
        eng.dispose()

    runner.upgrade("c42b7a9d1e6f")
    assert runner.current_revision() == "c42b7a9d1e6f"

    eng = runner.engine()
    try:
        with eng.connect() as conn:
            rows = conn.execute(
                sa.text(
                    "SELECT id, plan_id, billing_interval, monthly_credit_release, is_active, version "
                    "FROM plan_prices ORDER BY id"
                )
            ).mappings().all()
            by_id = {r["id"]: dict(r) for r in rows}

            # Historical v1 annual rows preserved as inactive
            for plan_id, old_rel, new_rel in (
                ("starter", 399, 499),
                ("creator", 879, 1099),
                ("pro", 1599, 1999),
            ):
                assert by_id[f"{plan_id}:annual:v1"]["is_active"] in (0, False)
                assert by_id[f"{plan_id}:annual:v1"]["monthly_credit_release"] == old_rel
                assert by_id[f"{plan_id}:annual:v2"]["is_active"] in (1, True)
                assert by_id[f"{plan_id}:annual:v2"]["monthly_credit_release"] == new_rel
    finally:
        eng.dispose()


def test_c42b7a9d1e6f_fails_when_only_plans_populated(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    runner = IsolatedAlembicRunner(tmp_path / "only_plans.db", tmp_path, monkeypatch)
    runner.upgrade("b6c1e84a7f20")

    eng = runner.engine()
    try:
        with eng.begin() as conn:
            conn.execute(
                sa.text(
                    "INSERT INTO plans (id, name, monthly_credits, price_cents, is_active, created_at) "
                    "VALUES ('free', 'Free', 100, 0, 1, :now)"
                ),
                {"now": datetime.now(timezone.utc)},
            )
    finally:
        eng.dispose()

    with pytest.raises(RuntimeError, match="Inconsistent plan catalog"):
        runner.upgrade("c42b7a9d1e6f")


def test_c42b7a9d1e6f_fails_when_only_plan_prices_populated(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    runner = IsolatedAlembicRunner(tmp_path / "only_prices.db", tmp_path, monkeypatch)
    runner.upgrade("b6c1e84a7f20")

    eng = runner.engine(foreign_keys=False)
    try:
        now = datetime.now(timezone.utc)
        with eng.begin() as conn:
            conn.execute(
                sa.text(
                    "INSERT INTO plan_prices "
                    "(id, plan_id, billing_interval, amount_cents, currency, monthly_credit_release, is_active, version, created_at, updated_at) "
                    "VALUES ('starter:annual:v1', 'starter', 'annual', 4790, 'USD', 399, 1, 1, :now, :now)"
                ),
                {"now": now},
            )
    finally:
        eng.dispose()

    with pytest.raises(RuntimeError, match="Inconsistent plan catalog"):
        runner.upgrade("c42b7a9d1e6f")


# ---------------------------------------------------------------------------
# 6. Duration Migration (04272198d866)
# ---------------------------------------------------------------------------


def test_duration_migration_upgrade_and_downgrade_on_sqlite(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    runner = IsolatedAlembicRunner(tmp_path / "duration.db", tmp_path, monkeypatch)
    runner.upgrade("785f0353a08a")

    eng = runner.engine()
    try:
        with eng.begin() as conn:
            conn.execute(
                sa.text(
                    "INSERT INTO video_jobs (id, user_id, prompt, provider, model, status, created_at) "
                    "VALUES ('j_dur', 'u1', 'ocean', 'veo', 'veo-2', 'queued', :now)"
                ),
                {"now": datetime.now(timezone.utc)},
            )
    finally:
        eng.dispose()

    runner.upgrade("04272198d866")
    eng = runner.engine()
    try:
        inspector = sa.inspect(eng)
        cols = {c["name"]: c for c in inspector.get_columns("video_jobs")}
        assert "duration_seconds" in cols
        assert cols["duration_seconds"]["nullable"] is False
        assert cols["duration_seconds"]["default"] is None
        with eng.connect() as conn:
            val = conn.execute(
                sa.text("SELECT duration_seconds FROM video_jobs WHERE id = 'j_dur'")
            ).scalar_one()
            assert val == 10
    finally:
        eng.dispose()

    runner.downgrade("785f0353a08a")
    eng = runner.engine()
    try:
        inspector = sa.inspect(eng)
        cols = {c["name"] for c in inspector.get_columns("video_jobs")}
        assert "duration_seconds" not in cols
        with eng.connect() as conn:
            row = conn.execute(
                sa.text("SELECT id FROM video_jobs WHERE id = 'j_dur'")
            ).scalar_one()
            assert row == "j_dur"
    finally:
        eng.dispose()


# ---------------------------------------------------------------------------
# 7. Boolean Portability (SQLite Runtime + Static PostgreSQL Dialect Checks)
# ---------------------------------------------------------------------------


def test_managed_video_models_boolean_defaults_on_sqlite(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    runner = IsolatedAlembicRunner(tmp_path / "booleans.db", tmp_path, monkeypatch)
    runner.upgrade("4f9a2b3c5e6d")

    eng = runner.engine()
    try:
        with eng.begin() as conn:
            conn.execute(
                sa.text(
                    "INSERT INTO managed_video_models ("
                    "id, provider_id, external_model_id, display_name, "
                    "generation_modes, input_types, supported_durations, "
                    "supported_resolutions, supported_aspect_ratios, "
                    "adapter_config, base_price_usd_micros, "
                    "rates_by_resolution, rates_by_audio"
                    ") VALUES ("
                    "'m1', 'veo', 'veo-2', 'Veo 2', "
                    "'[]', '[]', '[5]', '[\"720p\"]', '[\"16:9\"]', "
                    "'{}', 100000, '{}', '{}'"
                    ")"
                )
            )
        with eng.connect() as conn:
            row = conn.execute(
                sa.text(
                    "SELECT supports_audio, supports_dialogue, supports_reference_images, "
                    "is_enabled, is_archived FROM managed_video_models WHERE id = 'm1'"
                )
            ).mappings().one()
            assert bool(row["supports_audio"]) is False
            assert bool(row["supports_dialogue"]) is False
            assert bool(row["supports_reference_images"]) is False
            assert bool(row["is_enabled"]) is True
            assert bool(row["is_archived"]) is False
    finally:
        eng.dispose()


def test_postgresql_static_dialect_compilation_for_repaired_boolean_expressions():
    """Static PostgreSQL dialect compilation only — NOT a live PostgreSQL 16 test."""
    pg_dialect = postgresql.dialect()

    # 1. Verify 3e8f1b2c4a5d portable boolean update compiles with `IS false` (not `= 0`)
    users_tbl = sa.table(
        "users",
        sa.column("is_active", sa.Boolean()),
        sa.column("account_status", sa.String(50)),
    )
    stmt = (
        users_tbl.update()
        .where(
            users_tbl.c.is_active.is_(False),
            users_tbl.c.account_status != "deleted",
        )
        .values(account_status="deactivated")
    )
    compiled_sql = str(stmt.compile(dialect=pg_dialect, compile_kwargs={"literal_binds": True}))
    assert "is_active IS false" in compiled_sql
    assert "is_active = 0" not in compiled_sql

    # 2. Verify 4f9a2b3c5e6d boolean server defaults compile to `DEFAULT false` / `DEFAULT true`
    md = sa.MetaData()
    mvm = sa.Table(
        "managed_video_models",
        md,
        sa.Column("id", sa.String(100), primary_key=True),
        sa.Column("supports_audio", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("supports_dialogue", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("supports_reference_images", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("is_archived", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    ddl = str(CreateTable(mvm).compile(dialect=pg_dialect))
    assert "DEFAULT false" in ddl
    assert "DEFAULT true" in ddl
    assert "DEFAULT 0" not in ddl
    assert "DEFAULT 1" not in ddl


# ---------------------------------------------------------------------------
# 8. Downgrade Safety (Fresh Round-Trip + Known OAuth Downgrade Floor)
# ---------------------------------------------------------------------------


def test_fresh_database_full_roundtrip_head_base_head(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    runner = IsolatedAlembicRunner(tmp_path / "roundtrip.db", tmp_path, monkeypatch)
    runner.upgrade("head")
    assert runner.current_revision() == HEAD_REVISION

    runner.downgrade("base")
    assert runner.current_revision() is None

    eng = runner.engine()
    try:
        remaining = set(sa.inspect(eng).get_table_names()) - {"alembic_version"}
        assert remaining == set()
    finally:
        eng.dispose()

    runner.upgrade("head")
    assert runner.current_revision() == HEAD_REVISION


def test_e819b5d1a49f_downgrade_fails_safely_when_oauth_only_user_exists(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """Verify known downgrade floor: password_hash IS NULL blocks downgrade past e819b5d1a49f."""
    runner = IsolatedAlembicRunner(tmp_path / "oauth_downgrade.db", tmp_path, monkeypatch)
    runner.upgrade("e819b5d1a49f")

    now = datetime.now(timezone.utc)
    eng = runner.engine()
    try:
        with eng.begin() as conn:
            conn.execute(
                sa.text(
                    "INSERT INTO users (id, email, password_hash, is_active, created_at, updated_at) "
                    "VALUES ('u_oauth', 'oauth@example.com', NULL, 1, :now, :now)"
                ),
                {"now": now},
            )
    finally:
        eng.dispose()

    with pytest.raises(IntegrityError):
        runner.downgrade("c7248c02a221")


# ---------------------------------------------------------------------------
# 9. Phase 1A Corrections & Supplementary Safeguard Tests
# ---------------------------------------------------------------------------


def test_d6a56fea1445_backfills_orphaned_jobs_with_configured_legacy_user(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setenv("LEGACY_USER_EMAIL", "legacy-owner@example.com")
    runner = IsolatedAlembicRunner(tmp_path / "d6_backfill.db", tmp_path, monkeypatch)
    runner.upgrade(BASELINE_REVISION)

    now = datetime.now(timezone.utc)
    eng = runner.engine()
    try:
        with eng.begin() as conn:
            conn.execute(
                sa.text(
                    "INSERT INTO users (id, email, password_hash, is_active, created_at, updated_at) "
                    "VALUES ('u_legacy', 'legacy-owner@example.com', 'hash_pw', 1, :now, :now)"
                ),
                {"now": now},
            )
            conn.execute(
                sa.text(
                    "INSERT INTO video_jobs (id, prompt, provider, model, status, output_path, error, created_at) "
                    "VALUES "
                    "('j1', 'forest rain', 'veo', 'veo-2', 'completed', '/out/j1.mp4', NULL, :now), "
                    "('j2', 'city night', 'fal', 'wan-2', 'failed', NULL, 'timeout', :now)"
                ),
                {"now": now},
            )
    finally:
        eng.dispose()

    runner.upgrade("d6a56fea1445")
    assert runner.current_revision() == "d6a56fea1445"

    eng = runner.engine()
    try:
        inspector = sa.inspect(eng)
        cols = {c["name"]: c for c in inspector.get_columns("video_jobs")}
        assert cols["user_id"]["nullable"] is False
        indexes = {i["name"]: i for i in inspector.get_indexes("video_jobs")}
        assert "ix_video_jobs_user_id" in indexes
        assert indexes["ix_video_jobs_user_id"]["column_names"] == ["user_id"]
        assert not indexes["ix_video_jobs_user_id"]["unique"]

        with eng.connect() as conn:
            rows = {
                r["id"]: dict(r)
                for r in conn.execute(
                    sa.text(
                        "SELECT id, user_id, prompt, provider, model, status, output_path, error "
                        "FROM video_jobs ORDER BY id"
                    )
                ).mappings().all()
            }
            assert rows["j1"]["user_id"] == "u_legacy"
            assert rows["j1"]["prompt"] == "forest rain"
            assert rows["j1"]["output_path"] == "/out/j1.mp4"
            assert rows["j2"]["user_id"] == "u_legacy"
            assert rows["j2"]["error"] == "timeout"
    finally:
        eng.dispose()


def test_d6a56fea1445_fails_safely_when_configured_email_not_found_and_leaves_no_partial_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setenv("LEGACY_USER_EMAIL", "missing@example.com")
    runner = IsolatedAlembicRunner(tmp_path / "d6_missing_email.db", tmp_path, monkeypatch)
    runner.upgrade(BASELINE_REVISION)

    now = datetime.now(timezone.utc)
    eng = runner.engine()
    try:
        with eng.begin() as conn:
            conn.execute(
                sa.text(
                    "INSERT INTO users (id, email, password_hash, is_active, created_at, updated_at) "
                    "VALUES ('u_other', 'other@example.com', 'hash_pw', 1, :now, :now)"
                ),
                {"now": now},
            )
            conn.execute(
                sa.text(
                    "INSERT INTO video_jobs (id, prompt, provider, model, status, created_at) "
                    "VALUES ('j_orphan', 'mountain', 'veo', 'veo-2', 'queued', :now)"
                ),
                {"now": now},
            )
    finally:
        eng.dispose()

    with pytest.raises(RuntimeError, match="missing@example.com"):
        runner.upgrade("d6a56fea1445")

    assert runner.current_revision() == BASELINE_REVISION
    eng = runner.engine()
    try:
        inspector = sa.inspect(eng)
        assert "user_id" not in {c["name"] for c in inspector.get_columns("video_jobs")}
        assert "ix_video_jobs_user_id" not in {i["name"] for i in inspector.get_indexes("video_jobs")}
        with eng.connect() as conn:
            prompt = conn.execute(
                sa.text("SELECT prompt FROM video_jobs WHERE id = 'j_orphan'")
            ).scalar_one()
            assert prompt == "mountain"
    finally:
        eng.dispose()


def test_d6a56fea1445_empty_video_jobs_succeeds_without_configured_owner(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.delenv("LEGACY_USER_EMAIL", raising=False)
    runner = IsolatedAlembicRunner(tmp_path / "d6_empty_jobs.db", tmp_path, monkeypatch)
    runner.upgrade(BASELINE_REVISION)
    runner.upgrade("d6a56fea1445")
    assert runner.current_revision() == "d6a56fea1445"

    eng = runner.engine()
    try:
        inspector = sa.inspect(eng)
        cols = {c["name"]: c for c in inspector.get_columns("video_jobs")}
        assert cols["user_id"]["nullable"] is False
        assert "ix_video_jobs_user_id" in {i["name"] for i in inspector.get_indexes("video_jobs")}
    finally:
        eng.dispose()


def test_d6a56fea1445_preserves_existing_non_orphaned_user_ids(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setenv("LEGACY_USER_EMAIL", "legacy@example.com")
    runner = IsolatedAlembicRunner(tmp_path / "d6_preserve_owned.db", tmp_path, monkeypatch)
    runner.upgrade(BASELINE_REVISION)

    now = datetime.now(timezone.utc)
    eng = runner.engine()
    try:
        with eng.begin() as conn:
            conn.execute(
                sa.text(
                    "INSERT INTO users (id, email, password_hash, is_active, created_at, updated_at) "
                    "VALUES "
                    "('u_legacy', 'legacy@example.com', 'pw1', 1, :now, :now), "
                    "('u_existing', 'existing@example.com', 'pw2', 1, :now, :now)"
                ),
                {"now": now},
            )
            conn.execute(sa.text("ALTER TABLE video_jobs ADD COLUMN user_id VARCHAR(100) NULL"))
            conn.execute(
                sa.text(
                    "INSERT INTO video_jobs (id, user_id, prompt, provider, model, status, created_at) "
                    "VALUES "
                    "('j_owned', 'u_existing', 'owned prompt', 'veo', 'veo-2', 'queued', :now), "
                    "('j_null', NULL, 'orphan prompt', 'veo', 'veo-2', 'queued', :now)"
                ),
                {"now": now},
            )
    finally:
        eng.dispose()

    runner.upgrade("d6a56fea1445")
    assert runner.current_revision() == "d6a56fea1445"

    eng = runner.engine()
    try:
        with eng.connect() as conn:
            owners = dict(
                conn.execute(sa.text("SELECT id, user_id FROM video_jobs")).all()
            )
            assert owners == {"j_owned": "u_existing", "j_null": "u_legacy"}
    finally:
        eng.dispose()


def test_d6a56fea1445_accepts_compatible_preexisting_not_null_user_id_and_index(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.delenv("LEGACY_USER_EMAIL", raising=False)
    runner = IsolatedAlembicRunner(tmp_path / "d6_compatible_preexisting.db", tmp_path, monkeypatch)
    runner.upgrade(BASELINE_REVISION)

    now = datetime.now(timezone.utc)
    eng = runner.engine()
    try:
        with eng.begin() as conn:
            conn.execute(
                sa.text(
                    "INSERT INTO users (id, email, password_hash, is_active, created_at, updated_at) "
                    "VALUES ('u_1', 'u1@example.com', 'pw1', 1, :now, :now)"
                ),
                {"now": now},
            )
            conn.execute(sa.text("DROP TABLE video_jobs"))
            conn.execute(
                sa.text(
                    "CREATE TABLE video_jobs ("
                    "id VARCHAR(100) PRIMARY KEY NOT NULL, "
                    "user_id VARCHAR(100) NOT NULL, "
                    "prompt TEXT NOT NULL, "
                    "provider VARCHAR(100) NOT NULL, "
                    "model VARCHAR(200) NOT NULL, "
                    "status VARCHAR(50) NOT NULL DEFAULT 'queued', "
                    "output_path TEXT NULL, "
                    "error TEXT NULL, "
                    "created_at DATETIME NOT NULL, "
                    "started_at DATETIME NULL, "
                    "completed_at DATETIME NULL)"
                )
            )
            conn.execute(
                sa.text("CREATE INDEX ix_video_jobs_user_id ON video_jobs (user_id)")
            )
            conn.execute(
                sa.text(
                    "INSERT INTO video_jobs (id, user_id, prompt, provider, model, status, created_at) "
                    "VALUES ('j_valid', 'u_1', 'already owned', 'veo', 'veo-2', 'queued', :now)"
                ),
                {"now": now},
            )
    finally:
        eng.dispose()

    runner.upgrade("d6a56fea1445")
    assert runner.current_revision() == "d6a56fea1445"

    eng = runner.engine()
    try:
        with eng.connect() as conn:
            owner = conn.execute(
                sa.text("SELECT user_id FROM video_jobs WHERE id = 'j_valid'")
            ).scalar_one()
            assert owner == "u_1"
    finally:
        eng.dispose()


@pytest.mark.parametrize(
    "bad_column_ddl",
    [
        "ALTER TABLE video_jobs ADD COLUMN user_id INTEGER NULL",
        "ALTER TABLE video_jobs ADD COLUMN user_id VARCHAR(50) NULL",
        "ALTER TABLE video_jobs ADD COLUMN user_id TEXT NULL",
    ],
)
def test_d6a56fea1445_fails_safely_on_incompatible_preexisting_user_id_types(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, bad_column_ddl: str
):
    runner = IsolatedAlembicRunner(tmp_path / "d6_bad_type.db", tmp_path, monkeypatch)
    runner.upgrade(BASELINE_REVISION)

    eng = runner.engine()
    try:
        with eng.begin() as conn:
            conn.execute(sa.text(bad_column_ddl))
    finally:
        eng.dispose()

    with pytest.raises(RuntimeError, match="Incompatible pre-existing column 'video_jobs.user_id'"):
        runner.upgrade("d6a56fea1445")
    assert runner.current_revision() == BASELINE_REVISION


def test_d6a56fea1445_fails_safely_on_invalid_existing_user_id_reference(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    runner = IsolatedAlembicRunner(tmp_path / "d6_dangling_user.db", tmp_path, monkeypatch)
    runner.upgrade(BASELINE_REVISION)

    now = datetime.now(timezone.utc)
    eng = runner.engine()
    try:
        with eng.begin() as conn:
            conn.execute(sa.text("ALTER TABLE video_jobs ADD COLUMN user_id VARCHAR(100) NULL"))
            conn.execute(
                sa.text(
                    "INSERT INTO video_jobs (id, user_id, prompt, provider, model, status, created_at) "
                    "VALUES ('j_dangling', 'u_ghost', 'ghost', 'veo', 'veo-2', 'queued', :now)"
                ),
                {"now": now},
            )
    finally:
        eng.dispose()

    with pytest.raises(RuntimeError, match="not present in users"):
        runner.upgrade("d6a56fea1445")
    assert runner.current_revision() == BASELINE_REVISION


def test_d6a56fea1445_fails_safely_on_unique_preexisting_ownership_index(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    runner = IsolatedAlembicRunner(tmp_path / "d6_unique_idx.db", tmp_path, monkeypatch)
    runner.upgrade(BASELINE_REVISION)

    eng = runner.engine()
    try:
        with eng.begin() as conn:
            conn.execute(sa.text("ALTER TABLE video_jobs ADD COLUMN user_id VARCHAR(100) NULL"))
            conn.execute(
                sa.text("CREATE UNIQUE INDEX ix_video_jobs_user_id ON video_jobs (user_id)")
            )
    finally:
        eng.dispose()

    with pytest.raises(RuntimeError, match="Incompatible pre-existing index 'ix_video_jobs_user_id'"):
        runner.upgrade("d6a56fea1445")
    assert runner.current_revision() == BASELINE_REVISION


@pytest.mark.parametrize(
    "bad_index_ddl",
    [
        "CREATE INDEX ix_video_jobs_user_id ON video_jobs (provider)",
        "CREATE INDEX ix_video_jobs_user_id ON video_jobs (user_id, status)",
        "CREATE INDEX ix_video_jobs_user_id ON video_jobs (user_id) WHERE user_id IS NOT NULL",
    ],
)
def test_d6a56fea1445_fails_safely_on_wrong_column_preexisting_ownership_index(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, bad_index_ddl: str
):
    runner = IsolatedAlembicRunner(tmp_path / "d6_wrong_idx.db", tmp_path, monkeypatch)
    runner.upgrade(BASELINE_REVISION)

    eng = runner.engine()
    try:
        with eng.begin() as conn:
            conn.execute(sa.text("ALTER TABLE video_jobs ADD COLUMN user_id VARCHAR(100) NULL"))
            conn.execute(sa.text(bad_index_ddl))
    finally:
        eng.dispose()

    with pytest.raises(RuntimeError, match="Incompatible pre-existing index 'ix_video_jobs_user_id'"):
        runner.upgrade("d6a56fea1445")
    assert runner.current_revision() == BASELINE_REVISION


def test_d6a56fea1445_sqlite_failure_during_backfill_update_and_safe_retry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """Inject DB-level failure during backfill UPDATE; inspect SQLite state and verify safe retry."""
    monkeypatch.setenv("LEGACY_USER_EMAIL", "legacy@example.com")
    runner = IsolatedAlembicRunner(tmp_path / "d6_fail_backfill.db", tmp_path, monkeypatch)
    runner.upgrade(BASELINE_REVISION)

    now = datetime.now(timezone.utc)
    eng = runner.engine()
    try:
        with eng.begin() as conn:
            conn.execute(
                sa.text(
                    "INSERT INTO users (id, email, password_hash, is_active, created_at, updated_at) "
                    "VALUES ('u_legacy', 'legacy@example.com', 'pw1', 1, :now, :now)"
                ),
                {"now": now},
            )
            conn.execute(
                sa.text(
                    "INSERT INTO video_jobs (id, prompt, provider, model, status, created_at) "
                    "VALUES ('j_fail_update', 'ocean waves', 'veo', 'veo-2', 'queued', :now)"
                ),
                {"now": now},
            )
            # Pre-add nullable user_id so a BEFORE UPDATE trigger on video_jobs
            # survives until the backfill UPDATE step (batch_alter_table drops triggers
            # when recreating the table).
            conn.execute(sa.text("ALTER TABLE video_jobs ADD COLUMN user_id VARCHAR(100) NULL"))
            conn.execute(
                sa.text(
                    "CREATE TRIGGER trg_fail_backfill BEFORE UPDATE ON video_jobs "
                    "BEGIN SELECT RAISE(ABORT, 'simulated_backfill_failure'); END;"
                )
            )
    finally:
        eng.dispose()

    with pytest.raises((DatabaseError, IntegrityError), match="simulated_backfill_failure"):
        runner.upgrade("d6a56fea1445")

    # Inspect actual post-failure SQLite state
    assert runner.current_revision() == BASELINE_REVISION
    eng = runner.engine()
    try:
        inspector = sa.inspect(eng)
        cols = {c["name"]: c for c in inspector.get_columns("video_jobs")}
        assert "user_id" in cols
        assert cols["user_id"]["nullable"] is True
        assert "ix_video_jobs_user_id" not in {i["name"] for i in inspector.get_indexes("video_jobs")}
        with eng.connect() as conn:
            row = conn.execute(
                sa.text("SELECT id, user_id, prompt FROM video_jobs WHERE id = 'j_fail_update'")
            ).mappings().one()
            assert row["prompt"] == "ocean waves"
            assert row["user_id"] is None

        # Remove simulated failure trigger and retry
        with eng.begin() as conn:
            conn.execute(sa.text("DROP TRIGGER trg_fail_backfill"))
    finally:
        eng.dispose()

    runner.upgrade("d6a56fea1445")
    assert runner.current_revision() == "d6a56fea1445"
    eng = runner.engine()
    try:
        inspector = sa.inspect(eng)
        cols = {c["name"]: c for c in inspector.get_columns("video_jobs")}
        assert cols["user_id"]["nullable"] is False
        assert "ix_video_jobs_user_id" in {i["name"] for i in inspector.get_indexes("video_jobs")}
        with eng.connect() as conn:
            owner = conn.execute(
                sa.text("SELECT user_id FROM video_jobs WHERE id = 'j_fail_update'")
            ).scalar_one()
            assert owner == "u_legacy"
    finally:
        eng.dispose()


def test_d6a56fea1445_sqlite_failure_during_final_not_null_and_index_step_and_safe_retry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """Inject failure on the final batch_alter_table step; verify SQLite state and clean retry."""
    monkeypatch.setenv("LEGACY_USER_EMAIL", "legacy@example.com")
    runner = IsolatedAlembicRunner(tmp_path / "d6_fail_final.db", tmp_path, monkeypatch)
    runner.upgrade(BASELINE_REVISION)

    now = datetime.now(timezone.utc)
    eng = runner.engine()
    try:
        with eng.begin() as conn:
            conn.execute(
                sa.text(
                    "INSERT INTO users (id, email, password_hash, is_active, created_at, updated_at) "
                    "VALUES ('u_legacy', 'legacy@example.com', 'pw1', 1, :now, :now)"
                ),
                {"now": now},
            )
            conn.execute(
                sa.text(
                    "INSERT INTO video_jobs (id, prompt, provider, model, status, created_at) "
                    "VALUES ('j_fail_final', 'desert dunes', 'veo', 'veo-2', 'queued', :now)"
                ),
                {"now": now},
            )
    finally:
        eng.dispose()

    real_batch_alter = op.batch_alter_table
    call_count = {"n": 0}

    def _failing_second_batch_alter(*args, **kwargs):
        call_count["n"] += 1
        if call_count["n"] == 2:
            raise RuntimeError("simulated_final_alter_failure")
        return real_batch_alter(*args, **kwargs)

    monkeypatch.setattr(op, "batch_alter_table", _failing_second_batch_alter)
    with pytest.raises(RuntimeError, match="simulated_final_alter_failure"):
        runner.upgrade("d6a56fea1445")

    # Restore real batch_alter_table and inspect actual post-failure SQLite state
    monkeypatch.setattr(op, "batch_alter_table", real_batch_alter)
    assert runner.current_revision() == BASELINE_REVISION

    eng = runner.engine()
    try:
        inspector = sa.inspect(eng)
        cols = {c["name"]: c for c in inspector.get_columns("video_jobs")}
        # On SQLite with default pysqlite isolation_level, the first batch_alter_table
        # DDL may have committed nullable user_id while alembic_version stayed at 0000.
        if "user_id" in cols:
            assert cols["user_id"]["nullable"] is True
        assert "ix_video_jobs_user_id" not in {i["name"] for i in inspector.get_indexes("video_jobs")}
        with eng.connect() as conn:
            row = conn.execute(
                sa.text("SELECT id, prompt FROM video_jobs WHERE id = 'j_fail_final'")
            ).mappings().one()
            assert row["prompt"] == "desert dunes"
    finally:
        eng.dispose()

    # Safe retry must recognize and cleanly finish the partial SQLite state
    runner.upgrade("d6a56fea1445")
    assert runner.current_revision() == "d6a56fea1445"
    eng = runner.engine()
    try:
        inspector = sa.inspect(eng)
        cols = {c["name"]: c for c in inspector.get_columns("video_jobs")}
        assert cols["user_id"]["nullable"] is False
        assert "ix_video_jobs_user_id" in {i["name"] for i in inspector.get_indexes("video_jobs")}
        with eng.connect() as conn:
            row = conn.execute(
                sa.text("SELECT id, user_id, prompt FROM video_jobs WHERE id = 'j_fail_final'")
            ).mappings().one()
            assert row["user_id"] == "u_legacy"
            assert row["prompt"] == "desert dunes"
    finally:
        eng.dispose()


def test_c42b7a9d1e6f_populated_catalog_downgrade_restores_v1_and_preserves_v2_history(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    runner = IsolatedAlembicRunner(tmp_path / "pop_cat_downgrade.db", tmp_path, monkeypatch)
    runner.upgrade("b6c1e84a7f20")

    eng = runner.engine()
    try:
        _seed_plans_and_v1_prices(eng)
    finally:
        eng.dispose()

    runner.upgrade("c42b7a9d1e6f")
    assert runner.current_revision() == "c42b7a9d1e6f"

    runner.downgrade("b6c1e84a7f20")
    assert runner.current_revision() == "b6c1e84a7f20"

    eng = runner.engine()
    try:
        with eng.connect() as conn:
            rows = conn.execute(
                sa.text(
                    "SELECT id, plan_id, billing_interval, amount_cents, currency, "
                    "monthly_credit_release, is_active, version "
                    "FROM plan_prices ORDER BY id"
                )
            ).mappings().all()
            by_id = {r["id"]: dict(r) for r in rows}

            assert len(by_id) == 9  # 3 monthly v1 + 3 annual v1 + 3 annual v2 preserved
            for plan_id, monthly_amt, annual_amt, old_rel, new_rel in (
                ("starter", 499, 4790, 399, 499),
                ("creator", 1099, 10550, 879, 1099),
                ("pro", 1999, 19190, 1599, 1999),
            ):
                # Monthly v1 unchanged
                m1 = by_id[f"{plan_id}:monthly:v1"]
                assert m1["is_active"] in (1, True)
                assert m1["amount_cents"] == monthly_amt
                assert m1["currency"] == "USD"
                assert m1["monthly_credit_release"] == new_rel

                # Annual v1 active again with original values
                a1 = by_id[f"{plan_id}:annual:v1"]
                assert a1["is_active"] in (1, True)
                assert a1["amount_cents"] == annual_amt
                assert a1["currency"] == "USD"
                assert a1["monthly_credit_release"] == old_rel

                # Annual v2 preserved as inactive with its values intact
                a2 = by_id[f"{plan_id}:annual:v2"]
                assert a2["is_active"] in (0, False)
                assert a2["amount_cents"] == annual_amt
                assert a2["currency"] == "USD"
                assert a2["monthly_credit_release"] == new_rel
    finally:
        eng.dispose()


def test_offline_mode_behavior_baseline_d6_and_c42(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
):
    runner = IsolatedAlembicRunner(tmp_path / "offline_dummy.db", tmp_path, monkeypatch)

    # 1. Baseline 0000 supports offline fresh-DB DDL generation
    cfg_0000 = Config(str(ALEMBIC_INI))
    cfg_0000.set_main_option("sqlalchemy.url", runner.db_url)
    command.upgrade(cfg_0000, f"base:{BASELINE_REVISION}", sql=True)
    sql_0000 = capsys.readouterr().out
    assert "CREATE TABLE users" in sql_0000
    assert "CREATE UNIQUE INDEX ix_users_email" in sql_0000
    assert "CREATE TABLE video_jobs" in sql_0000

    # 2. d6a56fea1445 must fail explicitly in offline mode
    cfg_d6 = Config(str(ALEMBIC_INI))
    cfg_d6.set_main_option("sqlalchemy.url", runner.db_url)
    with pytest.raises(RuntimeError, match="offline --sql mode is not supported"):
        command.upgrade(cfg_d6, f"{BASELINE_REVISION}:d6a56fea1445", sql=True)

    # 3. c42b7a9d1e6f must fail explicitly in offline mode (upgrade and downgrade)
    cfg_c42 = Config(str(ALEMBIC_INI))
    cfg_c42.set_main_option("sqlalchemy.url", runner.db_url)
    with pytest.raises(RuntimeError, match="offline --sql mode is not supported"):
        command.upgrade(cfg_c42, "b6c1e84a7f20:c42b7a9d1e6f", sql=True)
    with pytest.raises(RuntimeError, match="offline --sql mode is not supported"):
        command.downgrade(cfg_c42, "c42b7a9d1e6f:b6c1e84a7f20", sql=True)


# ---------------------------------------------------------------------------
# 10. Phase 1A-Downgrade-Safety Tests (d6a56fea1445 & 0000 baseline)
# ---------------------------------------------------------------------------


def test_d6a56fea1445_downgrade_fails_safely_on_populated_migration_created_ownership(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    runner = IsolatedAlembicRunner(tmp_path / "d6_down_pop_created.db", tmp_path, monkeypatch)
    runner.upgrade("d6a56fea1445")

    now = datetime.now(timezone.utc)
    eng = runner.engine()
    try:
        with eng.begin() as conn:
            conn.execute(
                sa.text(
                    "INSERT INTO users (id, email, password_hash, is_active, created_at, updated_at) "
                    "VALUES ('u_1', 'u1@example.com', 'pw1', 1, :now, :now)"
                ),
                {"now": now},
            )
            conn.execute(
                sa.text(
                    "INSERT INTO video_jobs (id, user_id, prompt, provider, model, status, created_at) "
                    "VALUES ('j_1', 'u_1', 'sunrise', 'veo', 'veo-2', 'queued', :now)"
                ),
                {"now": now},
            )
    finally:
        eng.dispose()

    with pytest.raises(RuntimeError, match="Refusing to downgrade revision d6a56fea1445"):
        runner.downgrade(BASELINE_REVISION)

    assert runner.current_revision() == "d6a56fea1445"
    eng = runner.engine()
    try:
        inspector = sa.inspect(eng)
        cols = {c["name"] for c in inspector.get_columns("video_jobs")}
        indexes = {i["name"] for i in inspector.get_indexes("video_jobs")}
        assert "user_id" in cols
        assert "ix_video_jobs_user_id" in indexes
        with eng.connect() as conn:
            row = conn.execute(
                sa.text("SELECT id, user_id, prompt FROM video_jobs WHERE id = 'j_1'")
            ).mappings().one()
            assert row["user_id"] == "u_1"
            assert row["prompt"] == "sunrise"
    finally:
        eng.dispose()


def test_d6a56fea1445_downgrade_fails_safely_on_populated_preexisting_ownership(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.delenv("LEGACY_USER_EMAIL", raising=False)
    runner = IsolatedAlembicRunner(tmp_path / "d6_down_pop_preexisting.db", tmp_path, monkeypatch)
    runner.upgrade(BASELINE_REVISION)

    now = datetime.now(timezone.utc)
    eng = runner.engine()
    try:
        with eng.begin() as conn:
            conn.execute(
                sa.text(
                    "INSERT INTO users (id, email, password_hash, is_active, created_at, updated_at) "
                    "VALUES ('u_pre', 'pre@example.com', 'pw1', 1, :now, :now)"
                ),
                {"now": now},
            )
            conn.execute(sa.text("DROP TABLE video_jobs"))
            conn.execute(
                sa.text(
                    "CREATE TABLE video_jobs ("
                    "id VARCHAR(100) PRIMARY KEY NOT NULL, "
                    "user_id VARCHAR(100) NOT NULL, "
                    "prompt TEXT NOT NULL, "
                    "provider VARCHAR(100) NOT NULL, "
                    "model VARCHAR(200) NOT NULL, "
                    "status VARCHAR(50) NOT NULL DEFAULT 'queued', "
                    "output_path TEXT NULL, "
                    "error TEXT NULL, "
                    "created_at DATETIME NOT NULL, "
                    "started_at DATETIME NULL, "
                    "completed_at DATETIME NULL)"
                )
            )
            conn.execute(
                sa.text("CREATE INDEX ix_video_jobs_user_id ON video_jobs (user_id)")
            )
            conn.execute(
                sa.text(
                    "INSERT INTO video_jobs (id, user_id, prompt, provider, model, status, created_at) "
                    "VALUES ('j_pre', 'u_pre', 'preexisting job', 'veo', 'veo-2', 'queued', :now)"
                ),
                {"now": now},
            )
    finally:
        eng.dispose()

    runner.upgrade("d6a56fea1445")
    assert runner.current_revision() == "d6a56fea1445"

    with pytest.raises(RuntimeError, match="Refusing to downgrade revision d6a56fea1445"):
        runner.downgrade(BASELINE_REVISION)

    assert runner.current_revision() == "d6a56fea1445"
    eng = runner.engine()
    try:
        inspector = sa.inspect(eng)
        assert "user_id" in {c["name"] for c in inspector.get_columns("video_jobs")}
        assert "ix_video_jobs_user_id" in {i["name"] for i in inspector.get_indexes("video_jobs")}
        with eng.connect() as conn:
            row = conn.execute(
                sa.text("SELECT id, user_id, prompt FROM video_jobs WHERE id = 'j_pre'")
            ).mappings().one()
            assert row["user_id"] == "u_pre"
            assert row["prompt"] == "preexisting job"
    finally:
        eng.dispose()


def test_d6a56fea1445_downgrade_succeeds_when_video_jobs_empty(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    runner = IsolatedAlembicRunner(tmp_path / "d6_down_empty.db", tmp_path, monkeypatch)
    runner.upgrade("d6a56fea1445")
    runner.downgrade(BASELINE_REVISION)
    assert runner.current_revision() == BASELINE_REVISION

    eng = runner.engine()
    try:
        inspector = sa.inspect(eng)
        assert "user_id" not in {c["name"] for c in inspector.get_columns("video_jobs")}
        assert "ix_video_jobs_user_id" not in {i["name"] for i in inspector.get_indexes("video_jobs")}
    finally:
        eng.dispose()


def test_d6a56fea1445_downgrade_handles_missing_index_and_column_retry_states(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    # Case 1: index already dropped, user_id column still present (empty table)
    runner1 = IsolatedAlembicRunner(tmp_path / "d6_retry_no_idx.db", tmp_path, monkeypatch)
    runner1.upgrade("d6a56fea1445")
    eng1 = runner1.engine()
    try:
        with eng1.begin() as conn:
            conn.execute(sa.text("DROP INDEX ix_video_jobs_user_id"))
    finally:
        eng1.dispose()

    runner1.downgrade(BASELINE_REVISION)
    assert runner1.current_revision() == BASELINE_REVISION
    eng1 = runner1.engine()
    try:
        inspector = sa.inspect(eng1)
        assert "user_id" not in {c["name"] for c in inspector.get_columns("video_jobs")}
    finally:
        eng1.dispose()

    # Case 2: both index and user_id already dropped on empty table (retry after interrupted downgrade)
    runner2 = IsolatedAlembicRunner(tmp_path / "d6_retry_no_col.db", tmp_path, monkeypatch)
    runner2.upgrade(BASELINE_REVISION)
    runner2.stamp("d6a56fea1445")
    runner2.downgrade(BASELINE_REVISION)
    assert runner2.current_revision() == BASELINE_REVISION


def test_d6a56fea1445_downgrade_offline_mode_fails_explicitly(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    runner = IsolatedAlembicRunner(tmp_path / "d6_down_offline.db", tmp_path, monkeypatch)
    cfg = Config(str(ALEMBIC_INI))
    cfg.set_main_option("sqlalchemy.url", runner.db_url)
    with pytest.raises(RuntimeError, match="offline --sql mode is not supported"):
        command.downgrade(cfg, f"d6a56fea1445:{BASELINE_REVISION}", sql=True)


def _create_empty_video_jobs_table(conn: sa.Connection) -> None:
    conn.execute(
        sa.text(
            "CREATE TABLE video_jobs ("
            "id VARCHAR(100) PRIMARY KEY NOT NULL, "
            "prompt TEXT NOT NULL, "
            "provider VARCHAR(100) NOT NULL, "
            "model VARCHAR(200) NOT NULL, "
            "status VARCHAR(50) NOT NULL DEFAULT 'queued', "
            "output_path TEXT NULL, "
            "error TEXT NULL, "
            "created_at DATETIME NOT NULL, "
            "started_at DATETIME NULL, "
            "completed_at DATETIME NULL)"
        )
    )


def test_baseline_downgrade_succeeds_for_inline_unique_email_constraint_variant(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    db_path = tmp_path / "base_down_inline_uq.db"
    eng = _make_sqlite_engine(db_path, tmp_path)
    try:
        with eng.begin() as conn:
            conn.execute(
                sa.text(
                    "CREATE TABLE users ("
                    "id VARCHAR(100) PRIMARY KEY NOT NULL, "
                    "email VARCHAR(320) NOT NULL UNIQUE, "
                    "password_hash VARCHAR(255) NOT NULL, "
                    "is_active BOOLEAN NOT NULL DEFAULT 1, "
                    "created_at DATETIME NOT NULL, "
                    "updated_at DATETIME NOT NULL)"
                )
            )
            _create_empty_video_jobs_table(conn)
    finally:
        eng.dispose()

    runner = IsolatedAlembicRunner(db_path, tmp_path, monkeypatch)
    runner.upgrade(BASELINE_REVISION)
    assert runner.current_revision() == BASELINE_REVISION

    runner.downgrade("base")
    assert runner.current_revision() is None
    eng = runner.engine()
    try:
        remaining = set(sa.inspect(eng).get_table_names()) - {"alembic_version"}
        assert remaining == set()
    finally:
        eng.dispose()


def test_baseline_downgrade_succeeds_for_custom_named_unique_email_index_variant(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    db_path = tmp_path / "base_down_custom_idx.db"
    eng = _make_sqlite_engine(db_path, tmp_path)
    try:
        with eng.begin() as conn:
            conn.execute(
                sa.text(
                    "CREATE TABLE users ("
                    "id VARCHAR(100) PRIMARY KEY NOT NULL, "
                    "email VARCHAR(320) NOT NULL, "
                    "password_hash VARCHAR(255) NOT NULL, "
                    "is_active BOOLEAN NOT NULL DEFAULT 1, "
                    "created_at DATETIME NOT NULL, "
                    "updated_at DATETIME NOT NULL)"
                )
            )
            conn.execute(
                sa.text("CREATE UNIQUE INDEX uq_custom_users_email ON users (email)")
            )
            _create_empty_video_jobs_table(conn)
    finally:
        eng.dispose()

    runner = IsolatedAlembicRunner(db_path, tmp_path, monkeypatch)
    runner.upgrade(BASELINE_REVISION)
    assert runner.current_revision() == BASELINE_REVISION

    runner.downgrade("base")
    assert runner.current_revision() is None
    eng = runner.engine()
    try:
        remaining = set(sa.inspect(eng).get_table_names()) - {"alembic_version"}
        assert remaining == set()
    finally:
        eng.dispose()


def test_baseline_downgrade_succeeds_for_named_ix_users_email_variant(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    runner = IsolatedAlembicRunner(tmp_path / "base_down_named_idx.db", tmp_path, monkeypatch)
    runner.upgrade(BASELINE_REVISION)
    assert runner.current_revision() == BASELINE_REVISION

    runner.downgrade("base")
    assert runner.current_revision() is None
    eng = runner.engine()
    try:
        remaining = set(sa.inspect(eng).get_table_names()) - {"alembic_version"}
        assert remaining == set()
    finally:
        eng.dispose()


def test_baseline_downgrade_fails_safely_when_users_populated(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    runner = IsolatedAlembicRunner(tmp_path / "base_down_pop_users.db", tmp_path, monkeypatch)
    runner.upgrade(BASELINE_REVISION)

    now = datetime.now(timezone.utc)
    eng = runner.engine()
    try:
        with eng.begin() as conn:
            conn.execute(
                sa.text(
                    "INSERT INTO users (id, email, password_hash, is_active, created_at, updated_at) "
                    "VALUES ('u_keep', 'keep@example.com', 'pw1', 1, :now, :now)"
                ),
                {"now": now},
            )
    finally:
        eng.dispose()

    with pytest.raises(RuntimeError, match="Refusing to downgrade baseline revision"):
        runner.downgrade("base")

    assert runner.current_revision() == BASELINE_REVISION
    eng = runner.engine()
    try:
        tables = set(sa.inspect(eng).get_table_names())
        assert {"users", "video_jobs"}.issubset(tables)
        with eng.connect() as conn:
            email = conn.execute(
                sa.text("SELECT email FROM users WHERE id = 'u_keep'")
            ).scalar_one()
            assert email == "keep@example.com"
    finally:
        eng.dispose()


def test_baseline_downgrade_fails_safely_when_video_jobs_populated(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    runner = IsolatedAlembicRunner(tmp_path / "base_down_pop_jobs.db", tmp_path, monkeypatch)
    runner.upgrade(BASELINE_REVISION)

    now = datetime.now(timezone.utc)
    eng = runner.engine()
    try:
        with eng.begin() as conn:
            conn.execute(
                sa.text(
                    "INSERT INTO video_jobs (id, prompt, provider, model, status, created_at) "
                    "VALUES ('j_keep', 'preserve me', 'veo', 'veo-2', 'queued', :now)"
                ),
                {"now": now},
            )
    finally:
        eng.dispose()

    with pytest.raises(RuntimeError, match="Refusing to downgrade baseline revision"):
        runner.downgrade("base")

    assert runner.current_revision() == BASELINE_REVISION
    eng = runner.engine()
    try:
        tables = set(sa.inspect(eng).get_table_names())
        assert {"users", "video_jobs"}.issubset(tables)
        with eng.connect() as conn:
            prompt = conn.execute(
                sa.text("SELECT prompt FROM video_jobs WHERE id = 'j_keep'")
            ).scalar_one()
            assert prompt == "preserve me"
    finally:
        eng.dispose()


def test_baseline_downgrade_offline_mode_emits_deterministic_ddl(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
):
    runner = IsolatedAlembicRunner(tmp_path / "base_down_offline.db", tmp_path, monkeypatch)
    cfg = Config(str(ALEMBIC_INI))
    cfg.set_main_option("sqlalchemy.url", runner.db_url)
    command.downgrade(cfg, f"{BASELINE_REVISION}:base", sql=True)
    sql_out = capsys.readouterr().out
    assert "DROP TABLE video_jobs" in sql_out
    assert "DROP INDEX ix_users_email" in sql_out
    assert "DROP TABLE users" in sql_out
