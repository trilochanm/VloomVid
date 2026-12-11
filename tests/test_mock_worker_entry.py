from pathlib import Path
import sys

import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import URL

from backend.config import PROTECTED_ORIGINAL_DB_PATH, settings
from backend.database import connection as db_connection
from backend.mock_worker_entry import (
    MOCK_WORKER_DATABASE_ENV,
    MOCK_WORKER_GUARD_TABLE,
    MOCK_WORKER_GUARD_VALUE,
    MOCK_WORKER_OUTPUT_ENV,
    _configuration_from_environment,
    _ensure_mock_database_guard,
    main as mock_worker_main,
    validate_mock_worker_paths,
)


def _sqlite_url(path: Path) -> str:
    return URL.create(
        "sqlite",
        database=str(path.resolve()),
    ).render_as_string(hide_password=False)


def _configuration(root: Path, production_database: Path):
    root.mkdir(parents=True, exist_ok=True)
    database_path = root / "video_generator.db"
    output_path = root / "outputs"
    database_url = _sqlite_url(database_path)
    return {
        "database_url": database_url,
        "configured_database_url": database_url,
        "output_directory": str(output_path),
        "configured_output_directory": str(output_path),
        "provider_mode": "mock",
        "isolation_root": root,
        "production_database": production_database,
    }


def test_mock_worker_requires_dedicated_database_and_output_paths(tmp_path):
    mock_root = tmp_path / ".mock-worker"
    configuration = _configuration(
        mock_root,
        tmp_path / "video_generator.db",
    )

    paths = validate_mock_worker_paths(
        **{
            key: value
            for key, value in configuration.items()
            if key != "production_database"
        }
    )

    assert paths.database_path == (mock_root / "video_generator.db").resolve()
    assert paths.output_directory == (mock_root / "outputs").resolve()


@pytest.mark.parametrize(
    ("override", "message"),
    (
        ({"provider_mode": "fal"}, "VIDEO_PROVIDER"),
        (
            {"configured_database_url": "sqlite:///./video_generator.db"},
            "DATABASE_URL",
        ),
        (
            {"output_directory": "F:/production/outputs"},
            "OUTPUT_DIR",
        ),
        (
            {"configured_output_directory": "F:/production/outputs"},
            "OUTPUT_DIR",
        ),
    ),
)
def test_mock_worker_rejects_configuration_that_is_not_isolated(
    tmp_path, override, message
):
    configuration = _configuration(
        tmp_path / ".mock-worker",
        tmp_path / "video_generator.db",
    )
    configuration.update(override)
    configuration.pop("production_database")

    with pytest.raises(ValueError, match=message):
        validate_mock_worker_paths(**configuration)


def test_mock_worker_rejects_database_outside_dedicated_directory(tmp_path):
    mock_root = tmp_path / ".mock-worker"
    configuration = _configuration(mock_root, tmp_path / "video_generator.db")
    production_url = _sqlite_url(configuration["production_database"])
    configuration["database_url"] = production_url
    configuration["configured_database_url"] = production_url
    configuration.pop("production_database")

    with pytest.raises(ValueError, match="dedicated .mock-worker"):
        validate_mock_worker_paths(**configuration)


def test_mock_worker_requires_explicit_environment_configuration(monkeypatch):
    for name in (
        "VIDEO_PROVIDER",
        "DATABASE_URL",
        "OUTPUT_DIR",
        "VIDEO_MOCK_WORKER_DATABASE_URL",
        "VIDEO_MOCK_WORKER_OUTPUT_DIR",
    ):
        monkeypatch.delenv(name, raising=False)

    with pytest.raises(ValueError, match="VIDEO_PROVIDER=mock"):
        _configuration_from_environment()


def test_existing_database_without_mock_marker_is_rejected(tmp_path):
    database_path = tmp_path / ".mock-worker" / "unmarked.db"
    database_path.parent.mkdir(parents=True)
    database_path.write_bytes(b"")
    engine = create_engine(_sqlite_url(database_path))

    try:
        with pytest.raises(ValueError, match="no mock-worker isolation marker"):
            _ensure_mock_database_guard(engine, database_path)
    finally:
        engine.dispose()


def test_mock_database_guard_marks_new_database_and_accepts_it(tmp_path):
    database_path = tmp_path / ".mock-worker" / "marked.db"
    database_path.parent.mkdir(parents=True)
    engine = create_engine(_sqlite_url(database_path))

    try:
        _ensure_mock_database_guard(engine, database_path)
        with engine.connect() as connection:
            marker = connection.exec_driver_sql(
                f"SELECT marker FROM {MOCK_WORKER_GUARD_TABLE}"
            ).scalar_one()
        assert marker == MOCK_WORKER_GUARD_VALUE
        _ensure_mock_database_guard(engine, database_path)
    finally:
        engine.dispose()


def test_mock_database_guard_rejects_uninitialized_or_mismatched_engine(tmp_path):
    expected_path = tmp_path / ".mock-worker" / "expected.db"
    other_path = tmp_path / ".mock-worker" / "other.db"
    expected_path.parent.mkdir(parents=True)

    with pytest.raises(ValueError, match="not initialized"):
        _ensure_mock_database_guard(None, expected_path)

    other_engine = create_engine(_sqlite_url(other_path))
    try:
        with pytest.raises(ValueError, match="resolved database engine target"):
            _ensure_mock_database_guard(other_engine, expected_path)
    finally:
        other_engine.dispose()


def test_mock_worker_main_initializes_lazily_against_isolated_tmp_database(
    tmp_path, monkeypatch
):
    db_connection.reset_engine()
    assert db_connection.engine is None

    mock_root = tmp_path / ".mock-worker"
    database_path = (mock_root / "isolated_main.db").resolve()
    output_path = (mock_root / "outputs").resolve()
    database_url = f"sqlite:///{database_path.as_posix()}"

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("VIDEO_PROVIDER", "mock")
    monkeypatch.setenv("DATABASE_URL", database_url)
    monkeypatch.setenv("OUTPUT_DIR", str(output_path))
    monkeypatch.setenv(MOCK_WORKER_DATABASE_ENV, database_url)
    monkeypatch.setenv(MOCK_WORKER_OUTPUT_ENV, str(output_path))
    monkeypatch.setattr(settings, "DATABASE_URL", database_url)
    monkeypatch.setattr(sys, "argv", ["mock_worker_entry", "--initialize-only"])

    try:
        mock_worker_main()

        assert database_path.is_file()
        verify_engine = create_engine(database_url)
        try:
            with verify_engine.connect() as conn:
                marker = conn.exec_driver_sql(
                    f"SELECT marker FROM {MOCK_WORKER_GUARD_TABLE}"
                ).scalar_one()
            assert marker == MOCK_WORKER_GUARD_VALUE
        finally:
            verify_engine.dispose()
    finally:
        db_connection.reset_engine()


def test_mock_worker_main_fails_safely_on_missing_or_protected_database(
    tmp_path, monkeypatch
):
    db_connection.reset_engine()
    mock_root = tmp_path / ".mock-worker"
    output_path = (mock_root / "outputs").resolve()

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("VIDEO_PROVIDER", "mock")
    monkeypatch.setenv("OUTPUT_DIR", str(output_path))
    monkeypatch.setenv(MOCK_WORKER_OUTPUT_ENV, str(output_path))
    monkeypatch.setattr(sys, "argv", ["mock_worker_entry", "--initialize-only"])

    # Missing DATABASE_URL
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv(MOCK_WORKER_DATABASE_ENV, raising=False)
    monkeypatch.setattr(settings, "DATABASE_URL", "")
    with pytest.raises(ValueError, match="DATABASE_URL"):
        mock_worker_main()
    assert db_connection.engine is None

    # Protected original database target
    protected_url = f"sqlite:///{PROTECTED_ORIGINAL_DB_PATH.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", protected_url)
    monkeypatch.setenv(MOCK_WORKER_DATABASE_ENV, protected_url)
    monkeypatch.setattr(settings, "DATABASE_URL", protected_url)
    with pytest.raises(ValueError, match="dedicated .mock-worker"):
        mock_worker_main()
    assert db_connection.engine is None
