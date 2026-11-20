from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import URL

from backend.mock_worker_entry import (
    MOCK_WORKER_GUARD_TABLE,
    MOCK_WORKER_GUARD_VALUE,
    _configuration_from_environment,
    _ensure_mock_database_guard,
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
