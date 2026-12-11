"""Isolated unit tests for Track A — Database Configuration Safety (P0).

All tests use pytest ``tmp_path``, mocks, or in-memory validation only. No test
opens, connects to, or mutates any project database or backup file, and no test
executes ``Base.metadata.create_all()`` or Alembic migrations.
"""

from __future__ import annotations

from contextlib import contextmanager
import importlib.util
import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

from alembic.config import Config
import pytest
from sqlalchemy import create_engine

import backend.config as config_module
from backend.config import (
    ALEMBIC_PLACEHOLDER_URL,
    DatabaseConfigurationError,
    PROJECT_ENV_FILE,
    PROJECT_ROOT,
    PROTECTED_BACKUP_DIR,
    PROTECTED_ORIGINAL_DB_PATH,
    Settings,
    canonical_database_comparison_key,
    is_protected_sqlite_path,
    resolve_and_verify_alembic_database_url,
    resolve_database_url,
    settings,
)
from backend.database import connection


ALEMBIC_INI_PATH = PROJECT_ROOT / "alembic.ini"
ALEMBIC_ENV_PATH = PROJECT_ROOT / "alembic" / "env.py"


@pytest.fixture(autouse=True)
def _clean_connection_state(monkeypatch: pytest.MonkeyPatch):
    """Keep connection module state isolated between tests."""
    connection.reset_engine()
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setattr(settings, "DATABASE_URL", "")
    yield
    connection.reset_engine()


# ---------------------------------------------------------------------------
# 1. Missing / Unconfigured DATABASE_URL & Empty Environment Variables
# ---------------------------------------------------------------------------


def test_settings_default_database_url_is_empty_not_protected_original(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    fresh = Settings(_env_file=None)
    assert fresh.DATABASE_URL == ""


def test_settings_env_file_is_anchored_to_project_root_independent_of_cwd(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    assert Settings.model_config.get("env_file") == PROJECT_ENV_FILE
    assert PROJECT_ENV_FILE == PROJECT_ROOT / ".env"

    fake_env = tmp_path / "anchored.env"
    target_db = (tmp_path / "cwd_independent.db").resolve()
    fake_env.write_text(
        f"DATABASE_URL=sqlite:///{target_db.as_posix()}\n",
        encoding="utf-8",
    )
    other_cwd = tmp_path / "elsewhere"
    other_cwd.mkdir()
    monkeypatch.chdir(other_cwd)
    monkeypatch.delenv("DATABASE_URL", raising=False)

    loaded = Settings(_env_file=fake_env)
    assert loaded.DATABASE_URL == f"sqlite:///{target_db.as_posix()}"


@pytest.mark.parametrize("raw_url", [None, "", "   ", ALEMBIC_PLACEHOLDER_URL])
def test_resolve_database_url_rejects_missing_or_placeholder(raw_url):
    with pytest.raises(DatabaseConfigurationError, match="DATABASE_URL is not configured"):
        resolve_database_url(raw_url)


def test_alembic_resolver_rejects_missing_database_url():
    with pytest.raises(DatabaseConfigurationError, match="No explicit database target"):
        resolve_and_verify_alembic_database_url(
            config_url=ALEMBIC_PLACEHOLDER_URL,
            settings_url="",
            env_url=None,
        )


def test_empty_env_var_is_rejected_consistently_in_connection_and_alembic(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    db_file = (tmp_path / "valid.db").resolve()
    valid_url = f"sqlite:///{db_file.as_posix()}"
    monkeypatch.setattr(settings, "DATABASE_URL", valid_url)
    monkeypatch.setenv("DATABASE_URL", "   ")

    with pytest.raises(DatabaseConfigurationError, match="set but empty"):
        connection.build_engine()

    with pytest.raises(DatabaseConfigurationError, match="set but empty"):
        connection.SessionLocal()

    with pytest.raises(DatabaseConfigurationError, match="set but empty"):
        resolve_and_verify_alembic_database_url(
            config_url=ALEMBIC_PLACEHOLDER_URL,
            settings_url=valid_url,
            env_url="   ",
        )


def test_build_engine_session_get_db_and_init_db_fail_safely_when_missing(monkeypatch):
    monkeypatch.setattr(settings, "DATABASE_URL", "")
    create_all_mock = MagicMock()
    monkeypatch.setattr(connection.Base.metadata, "create_all", create_all_mock)

    with pytest.raises(DatabaseConfigurationError, match="DATABASE_URL is not configured"):
        connection.build_engine()

    with pytest.raises(DatabaseConfigurationError, match="DATABASE_URL is not configured"):
        connection.SessionLocal()

    with pytest.raises(DatabaseConfigurationError, match="DATABASE_URL is not configured"):
        next(connection.get_db())

    with pytest.raises(DatabaseConfigurationError, match="DATABASE_URL is not configured"):
        connection.init_db()

    create_all_mock.assert_not_called()


# ---------------------------------------------------------------------------
# 2. Explicit Valid SQLite & PostgreSQL Targets (Driver Preservation)
# ---------------------------------------------------------------------------


def test_explicit_valid_sqlite_target_in_tmp_path(tmp_path: Path):
    db_file = (tmp_path / "isolated_dev.db").resolve()
    raw_url = f"sqlite:///{db_file.as_posix()}"

    resolved = resolve_database_url(raw_url)
    assert resolved == f"sqlite:///{db_file.as_posix()}"

    eng = connection.build_engine(resolved)
    try:
        assert eng.url.get_backend_name() == "sqlite"
        assert Path(eng.url.database).resolve() == db_file
    finally:
        eng.dispose()


@pytest.mark.parametrize("driver", ["sqlite", "sqlite+pysqlite", "sqlite+aiosqlite"])
def test_sqlite_driver_name_is_preserved(tmp_path: Path, driver: str):
    db_file = (tmp_path / "driver_test.db").resolve()
    raw_url = f"{driver}:///{db_file.as_posix()}"
    assert resolve_database_url(raw_url) == f"{driver}:///{db_file.as_posix()}"


def test_explicit_valid_postgresql_target_passes_validation():
    pg_url = "postgresql+psycopg://prismxp:p%40ss%23word@db.internal:5432/prismxp_prod"
    assert resolve_database_url(pg_url) == pg_url


# ---------------------------------------------------------------------------
# 3. Strict SQLite URL Validation & In-Memory Handling (C1, M2)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "malformed_url",
    [
        "sqlite://video_generator.db",
        "sqlite://localhost/dev.db",
        "sqlite://user:pass@localhost:5432/dev.db",
        "sqlite://",
        "sqlite:///",
        "sqlite+pysqlite://",
        "sqlite+pysqlite:///",
    ],
)
@pytest.mark.parametrize("allow_memory", [False, True])
def test_malformed_or_ambiguous_sqlite_urls_never_coerce_to_memory(
    malformed_url: str, allow_memory: bool
):
    with pytest.raises(DatabaseConfigurationError):
        resolve_database_url(malformed_url, allow_memory=allow_memory)


def test_explicit_memory_url_only_allowed_when_explicitly_permitted():
    assert resolve_database_url("sqlite:///:memory:", allow_memory=True) == "sqlite:///:memory:"
    assert (
        resolve_database_url("sqlite+pysqlite:///:memory:", allow_memory=True)
        == "sqlite+pysqlite:///:memory:"
    )

    with pytest.raises(DatabaseConfigurationError, match="Ambiguous or non-persistent"):
        resolve_database_url("sqlite:///:memory:", allow_memory=False)


@pytest.mark.parametrize(
    "uri_or_encoded_url",
    [
        "sqlite:///./video%5fgenerator.db",
        "sqlite:///./video_generator%2edb",
        "sqlite:///./video%5fgenerator.db?uri=true",
        "sqlite:///./dev.db?uri=true",
        "sqlite:///./dev.db?URI=1",
        "sqlite:///file:video_generator.db?uri=true",
        "sqlite:///file:./dev.db",
        "sqlite:///./backups/..%2fvideo_generator.db",
    ],
)
def test_rejects_sqlite_uri_mode_file_prefix_and_percent_encoded_paths(
    uri_or_encoded_url: str,
):
    with pytest.raises(DatabaseConfigurationError):
        resolve_database_url(uri_or_encoded_url, allow_memory=True)


# ---------------------------------------------------------------------------
# 4. Relative, Absolute & Windows Path Variants (H4)
# ---------------------------------------------------------------------------


def test_relative_sqlite_path_resolves_to_absolute_independent_of_cwd(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    anchor = tmp_path / "project_anchor"
    anchor.mkdir()
    other_cwd = tmp_path / "other_cwd"
    other_cwd.mkdir()
    monkeypatch.chdir(other_cwd)

    resolved = resolve_database_url("sqlite:///./sub/test_dev.db", base_dir=anchor)
    expected = (anchor / "sub" / "test_dev.db").resolve()
    assert resolved == f"sqlite:///{expected.as_posix()}"


def test_absolute_sqlite_path_normalizes_dot_segments(tmp_path: Path):
    nested = tmp_path / "a" / "b" / ".." / "dev_copy.db"
    resolved = resolve_database_url(f"sqlite:///{nested.as_posix()}")
    expected = (tmp_path / "a" / "dev_copy.db").resolve()
    assert resolved == f"sqlite:///{expected.as_posix()}"


def test_windows_path_variants_validation(tmp_path: Path):
    # Backslash absolute path
    win_abs = tmp_path / "win_dev.db"
    assert (
        resolve_database_url(f"sqlite:///{str(win_abs)}")
        == f"sqlite:///{win_abs.resolve().as_posix()}"
    )

    # Extended-length path to a non-protected temp file
    ext_valid = f"sqlite:///\\\\?\\{win_abs.resolve()}"
    assert resolve_database_url(ext_valid) == f"sqlite:///{win_abs.resolve().as_posix()}"

    # Extended-length path to protected original database MUST be rejected
    ext_protected = f"sqlite:///\\\\?\\{PROTECTED_ORIGINAL_DB_PATH}"
    with pytest.raises(DatabaseConfigurationError, match="protected original database"):
        resolve_database_url(ext_protected)

    # Malformed 4-slash Windows drive path
    with pytest.raises(DatabaseConfigurationError, match="three slashes"):
        resolve_database_url(f"sqlite:////{PROTECTED_ORIGINAL_DB_PATH.as_posix()}")

    # Ambiguous drive-relative Windows path
    with pytest.raises(DatabaseConfigurationError, match="drive-relative"):
        resolve_database_url("sqlite:///F:video_generator.db")

    # UNC path rejected
    with pytest.raises(DatabaseConfigurationError, match="UNC"):
        resolve_database_url(r"sqlite:///\\localhost\F$\Trilochan\ai-video-generator\video_generator.db")
    with pytest.raises(DatabaseConfigurationError, match="UNC"):
        resolve_database_url(r"sqlite:///\\?\UNC\localhost\F$\video_generator.db")


@pytest.mark.skipif(os.name != "nt", reason="Windows-specific root-relative and case rules")
def test_windows_root_relative_and_case_insensitive_comparison(tmp_path: Path):
    with pytest.raises(DatabaseConfigurationError, match="root-relative"):
        resolve_database_url("sqlite:////Trilochan/ai-video-generator/video_generator.db")

    # Case-only difference for a non-existent file on Windows resolves to the same target
    anchor = tmp_path / "repo"
    anchor.mkdir()
    resolved = resolve_and_verify_alembic_database_url(
        config_url=ALEMBIC_PLACEHOLDER_URL,
        settings_url="sqlite:///./CaseTest.db",
        env_url=f"sqlite:///{(anchor / 'casetest.db').resolve().as_posix()}",
        base_dir=anchor,
    )
    assert canonical_database_comparison_key(resolved) == canonical_database_comparison_key(
        f"sqlite:///{(anchor / 'casetest.db').resolve().as_posix()}"
    )


def test_alembic_resolver_accepts_matching_relative_and_absolute_urls(tmp_path: Path):
    anchor = tmp_path / "repo"
    anchor.mkdir()
    target = (anchor / "dev_target.db").resolve()
    abs_url = f"sqlite:///{target.as_posix()}"

    resolved = resolve_and_verify_alembic_database_url(
        config_url=ALEMBIC_PLACEHOLDER_URL,
        settings_url="sqlite:///./dev_target.db",
        env_url=abs_url,
        base_dir=anchor,
    )
    assert resolved == abs_url


# ---------------------------------------------------------------------------
# 5. Rejection of Protected Original DB, Root-Level Backups, backups/, Hardlinks (C2, L2)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "protected_url",
    [
        "sqlite:///./video_generator.db",
        "sqlite:///video_generator.db",
        r"sqlite:///.\video_generator.db",
        "sqlite:///./VIDEO_GENERATOR.DB",
        f"sqlite:///{PROTECTED_ORIGINAL_DB_PATH.as_posix()}",
        f"sqlite:///{str(PROTECTED_ORIGINAL_DB_PATH)}",
        "sqlite:///./backups/../video_generator.db",
    ],
)
def test_rejects_protected_original_database_variants(protected_url: str):
    assert is_protected_sqlite_path(PROTECTED_ORIGINAL_DB_PATH) is True
    with pytest.raises(DatabaseConfigurationError, match="protected original database"):
        resolve_database_url(protected_url)


@pytest.mark.parametrize(
    "backup_url",
    [
        "sqlite:///./backups/video_generator_dev_pre_migration_20261125.db",
        "sqlite:///./BACKUPS/nested/new_snapshot.db",
        f"sqlite:///{(PROTECTED_BACKUP_DIR / 'video_generator_dev_pre_billing_v1_20261121.db').as_posix()}",
        "sqlite:///./video_generator.db.pre_managed_models_20261027.bak",
        "sqlite:///./video_generator.db.pre_phase3_1_verified.bak",
        "sqlite:///./video_generator.pre-image-path-20261019-002512.db",
        f"sqlite:///{(PROJECT_ROOT / 'video_generator.pre-image-path-20261019-002512.db').as_posix()}",
    ],
)
def test_rejects_protected_backup_and_root_backup_paths(backup_url: str):
    with pytest.raises(DatabaseConfigurationError, match="protected backup path"):
        resolve_database_url(backup_url)


def test_rejects_hardlink_to_protected_database(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    fake_protected = tmp_path / "protected_original.db"
    fake_protected.write_bytes(b"placeholder")
    alias = tmp_path / "innocent_alias.db"
    try:
        os.link(fake_protected, alias)
    except OSError:
        # Restricted environments may disallow creating filesystem hardlinks;
        # create a distinct temp file and simulate samefile() matching the inode.
        alias.write_bytes(b"placeholder")
        real_samefile = os.path.samefile

        def fake_samefile(a, b):
            pair = {Path(a).resolve(), Path(b).resolve()}
            if pair == {alias.resolve(), fake_protected.resolve()}:
                return True
            return real_samefile(a, b)

        monkeypatch.setattr(os.path, "samefile", fake_samefile)

    monkeypatch.setattr(config_module, "PROTECTED_ORIGINAL_DB_PATH", fake_protected.resolve())

    assert is_protected_sqlite_path(alias) is True
    with pytest.raises(DatabaseConfigurationError, match="protected original database"):
        resolve_database_url(f"sqlite:///{alias.as_posix()}")


def test_alembic_resolver_rejects_protected_original_database():
    with pytest.raises(DatabaseConfigurationError, match="protected original database"):
        resolve_and_verify_alembic_database_url(
            config_url=ALEMBIC_PLACEHOLDER_URL,
            settings_url="sqlite:///./video_generator.db",
            env_url="sqlite:///./video_generator.db",
        )


# ---------------------------------------------------------------------------
# 6. Engine / Session Lifecycle, Post-Import Mutation & Synchronization (C3, H3)
# ---------------------------------------------------------------------------


def test_connection_module_does_not_create_engine_at_import():
    # After clean reset (matching fresh import semantics), engine is None.
    assert connection.engine is None
    assert connection._bound_sessionmaker is None


def test_engine_reuses_cached_instance_when_config_unchanged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    db_file = (tmp_path / "stable.db").resolve()
    url = f"sqlite:///{db_file.as_posix()}"
    monkeypatch.setattr(settings, "DATABASE_URL", url)

    eng1 = connection.get_engine()
    eng2 = connection.get_engine()
    assert eng1 is eng2
    assert connection._bound_sessionmaker_engine is eng1


def test_post_import_config_mutation_is_detected_and_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    db_a = (tmp_path / "a.db").resolve()
    db_b = (tmp_path / "b.db").resolve()
    url_a = f"sqlite:///{db_a.as_posix()}"
    url_b = f"sqlite:///{db_b.as_posix()}"

    monkeypatch.setattr(settings, "DATABASE_URL", url_a)
    first_engine = connection.get_engine()
    assert first_engine is not None

    # Switching settings.DATABASE_URL without reset_engine() must fail (no stale engine use)
    monkeypatch.setattr(settings, "DATABASE_URL", url_b)
    with pytest.raises(DatabaseConfigurationError, match="changed after the database engine"):
        connection.SessionLocal()

    # Switching settings.DATABASE_URL to protected DB must fail
    monkeypatch.setattr(settings, "DATABASE_URL", "sqlite:///./video_generator.db")
    with pytest.raises(DatabaseConfigurationError, match="protected original database"):
        connection.SessionLocal()

    # Switching os.environ["DATABASE_URL"] to disagree with settings must fail
    monkeypatch.setattr(settings, "DATABASE_URL", url_a)
    monkeypatch.setenv("DATABASE_URL", url_b)
    with pytest.raises(DatabaseConfigurationError, match="Database target mismatch"):
        connection.SessionLocal()

    # After explicit reset_engine(), the new valid target works cleanly
    connection.reset_engine()
    monkeypatch.setattr(settings, "DATABASE_URL", url_b)
    monkeypatch.setenv("DATABASE_URL", url_b)
    second_engine = connection.get_engine()
    assert Path(second_engine.url.database).resolve() == db_b


def test_externally_injected_engine_synchronizes_sessionmaker_and_blocks_protected(
    tmp_path: Path,
):
    # Compatibility with existing tests that assign connection.engine directly
    custom_engine = create_engine("sqlite://", future=True)
    try:
        connection.engine = custom_engine
        session = connection.SessionLocal()
        try:
            assert session.get_bind() is custom_engine
            assert connection._bound_sessionmaker_engine is custom_engine
        finally:
            session.close()
    finally:
        connection.reset_engine()

    # Externally injected engine targeting protected DB is still rejected
    fake_protected_engine = SimpleNamespace(
        url=config_module.make_url(f"sqlite:///{PROTECTED_ORIGINAL_DB_PATH.as_posix()}")
    )
    connection.engine = fake_protected_engine
    try:
        with pytest.raises(DatabaseConfigurationError, match="protected database path"):
            connection.SessionLocal()
    finally:
        connection.engine = None
        connection._bound_sessionmaker = None
        connection._bound_sessionmaker_engine = None


def test_init_db_calls_create_all_only_with_validated_engine(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    db_file = (tmp_path / "init_validated.db").resolve()
    url = f"sqlite:///{db_file.as_posix()}"
    monkeypatch.setattr(settings, "DATABASE_URL", url)

    create_all_mock = MagicMock()
    monkeypatch.setattr(connection.Base.metadata, "create_all", create_all_mock)

    connection.init_db()

    create_all_mock.assert_called_once()
    bound_engine = create_all_mock.call_args.kwargs["bind"]
    assert Path(bound_engine.url.database).resolve() == db_file


# ---------------------------------------------------------------------------
# 7. Application / Environment / Alembic Target Mismatch & alembic/env.py (H2, H3)
# ---------------------------------------------------------------------------


def test_alembic_resolver_rejects_settings_vs_env_mismatch(tmp_path: Path):
    db_a = (tmp_path / "a.db").resolve()
    db_b = (tmp_path / "b.db").resolve()

    with pytest.raises(DatabaseConfigurationError, match="Database target mismatch"):
        resolve_and_verify_alembic_database_url(
            config_url=ALEMBIC_PLACEHOLDER_URL,
            settings_url=f"sqlite:///{db_a.as_posix()}",
            env_url=f"sqlite:///{db_b.as_posix()}",
        )


def test_alembic_resolver_rejects_settings_vs_alembic_config_mismatch(tmp_path: Path):
    db_a = (tmp_path / "a.db").resolve()
    db_c = (tmp_path / "c.db").resolve()

    with pytest.raises(DatabaseConfigurationError, match="Database target mismatch"):
        resolve_and_verify_alembic_database_url(
            config_url=f"sqlite:///{db_c.as_posix()}",
            settings_url=f"sqlite:///{db_a.as_posix()}",
            env_url=f"sqlite:///{db_a.as_posix()}",
        )


def test_alembic_resolver_rejects_missing_settings_when_config_url_set(tmp_path: Path):
    db_a = (tmp_path / "a.db").resolve()
    with pytest.raises(DatabaseConfigurationError, match="Application settings.DATABASE_URL is empty"):
        resolve_and_verify_alembic_database_url(
            config_url=f"sqlite:///{db_a.as_posix()}",
            settings_url="",
            env_url=None,
        )


@pytest.mark.parametrize("ambiguous_url", ["sqlite://", "sqlite:///:memory:", "sqlite:///"])
def test_alembic_resolver_rejects_non_persistent_sqlite_urls(ambiguous_url: str):
    with pytest.raises(DatabaseConfigurationError, match="Ambiguous or non-persistent"):
        resolve_and_verify_alembic_database_url(
            config_url=ALEMBIC_PLACEHOLDER_URL,
            settings_url=ambiguous_url,
            env_url=ambiguous_url,
        )


def test_resolve_database_url_rejects_invalid_and_incomplete_urls():
    with pytest.raises(DatabaseConfigurationError, match="Invalid DATABASE_URL"):
        resolve_database_url("not-a-valid-database-url")

    with pytest.raises(DatabaseConfigurationError, match="missing database name"):
        resolve_database_url("postgresql://localhost:5432")


def _execute_alembic_env(
    monkeypatch: pytest.MonkeyPatch,
    *,
    offline: bool,
    settings_url: str,
    env_url: str | None,
    config_url: str | None = None,
):
    """Load and execute alembic/env.py in isolation with mocked Alembic context."""
    import alembic
    import sqlalchemy

    cfg = Config(str(ALEMBIC_INI_PATH))
    cfg.config_file_name = None  # Avoid mutating global logging config during test
    if config_url is not None:
        cfg.set_main_option("sqlalchemy.url", config_url)

    captured: dict[str, object] = {}

    @contextmanager
    def fake_begin_transaction():
        yield

    def fake_configure(**kwargs):
        captured["configure_kwargs"] = kwargs

    def fake_run_migrations():
        captured["ran_migrations"] = True

    fake_context = SimpleNamespace(
        config=cfg,
        is_offline_mode=lambda: offline,
        configure=fake_configure,
        begin_transaction=fake_begin_transaction,
        run_migrations=fake_run_migrations,
    )

    fake_conn = MagicMock()
    fake_connectable = MagicMock()
    fake_connectable.connect.return_value.__enter__.return_value = fake_conn

    def fake_engine_from_config(section, **kwargs):
        captured["engine_from_config_url"] = section.get("sqlalchemy.url")
        return fake_connectable

    monkeypatch.setattr(alembic, "context", fake_context)
    monkeypatch.setattr(sqlalchemy, "engine_from_config", fake_engine_from_config)
    monkeypatch.setattr(settings, "DATABASE_URL", settings_url)
    if env_url is None:
        monkeypatch.delenv("DATABASE_URL", raising=False)
    else:
        monkeypatch.setenv("DATABASE_URL", env_url)

    spec = importlib.util.spec_from_file_location("test_isolated_alembic_env", ALEMBIC_ENV_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec is not None and spec.loader is not None
    spec.loader.exec_module(module)
    return cfg, captured


def test_alembic_env_offline_handles_percent_encoded_postgres_password_without_engine(
    monkeypatch: pytest.MonkeyPatch,
):
    pg_url = "postgresql+psycopg://prismxp:p%40ss%25word@db.internal:5432/prismxp_prod"
    cfg, captured = _execute_alembic_env(
        monkeypatch,
        offline=True,
        settings_url=pg_url,
        env_url=pg_url,
    )

    assert cfg.get_main_option("sqlalchemy.url") == pg_url
    assert captured["configure_kwargs"]["url"] == pg_url
    assert captured["ran_migrations"] is True
    # Offline mode must never construct an application engine
    assert connection.engine is None


def test_alembic_env_online_passes_unescaped_percent_encoded_postgres_url(
    monkeypatch: pytest.MonkeyPatch,
):
    pg_url = "postgresql+psycopg://prismxp:p%40ss%23word@db.internal:5432/prismxp_prod"
    cfg, captured = _execute_alembic_env(
        monkeypatch,
        offline=False,
        settings_url=pg_url,
        env_url=pg_url,
    )

    assert cfg.get_main_option("sqlalchemy.url") == pg_url
    assert captured["engine_from_config_url"] == pg_url
    assert captured["ran_migrations"] is True
    assert connection.engine is None


def test_alembic_env_rejects_mismatched_or_protected_url_before_engine_creation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    db_a = (tmp_path / "a.db").resolve()
    db_b = (tmp_path / "b.db").resolve()

    with pytest.raises(DatabaseConfigurationError, match="Database target mismatch"):
        _execute_alembic_env(
            monkeypatch,
            offline=True,
            settings_url=f"sqlite:///{db_a.as_posix()}",
            env_url=f"sqlite:///{db_b.as_posix()}",
        )
    assert connection.engine is None

    with pytest.raises(DatabaseConfigurationError, match="protected original database"):
        _execute_alembic_env(
            monkeypatch,
            offline=True,
            settings_url="sqlite:///./video_generator.db",
            env_url="sqlite:///./video_generator.db",
        )
    assert connection.engine is None
