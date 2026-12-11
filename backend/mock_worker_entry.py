import argparse
import logging
import os
import signal
import threading
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy.engine import make_url

from backend.config import settings


logger = logging.getLogger(__name__)
MOCK_WORKER_DATABASE_ENV = "VIDEO_MOCK_WORKER_DATABASE_URL"
MOCK_WORKER_OUTPUT_ENV = "VIDEO_MOCK_WORKER_OUTPUT_DIR"
MOCK_WORKER_GUARD_TABLE = "mock_worker_database_guard"
MOCK_WORKER_GUARD_VALUE = "isolated-mock-worker-v1"


@dataclass(frozen=True)
class MockWorkerPaths:
    database_path: Path
    output_directory: Path


def _sqlite_path(database_url: str, *, require_absolute: bool) -> Path:
    url = make_url(database_url)
    if url.get_backend_name() != "sqlite" or not url.database:
        raise ValueError("Mock worker requires a file-backed SQLite database.")
    if url.database == ":memory:":
        raise ValueError("Mock worker database must persist to an isolated file.")

    path = Path(url.database).expanduser()
    if require_absolute and not path.is_absolute():
        raise ValueError("Mock worker database path must be absolute.")
    return path.resolve()


def validate_mock_worker_paths(
    *,
    database_url: str,
    configured_database_url: str,
    output_directory: str,
    configured_output_directory: str,
    provider_mode: str,
    isolation_root: Path,
) -> MockWorkerPaths:
    if provider_mode.strip().lower() != "mock":
        raise ValueError("VIDEO_PROVIDER must explicitly be set to 'mock'.")

    database_path = _sqlite_path(database_url, require_absolute=True)
    configured_database_path = _sqlite_path(
        configured_database_url,
        require_absolute=False,
    )
    if database_path != configured_database_path:
        raise ValueError(
            "DATABASE_URL must point to the explicitly isolated mock-worker database."
        )

    root = isolation_root.resolve()
    try:
        database_path.relative_to(root)
    except ValueError as error:
        raise ValueError(
            "Mock worker database must be inside the dedicated .mock-worker directory."
        ) from error

    output_path = Path(output_directory).expanduser()
    if not output_path.is_absolute():
        raise ValueError("Mock worker output directory must be absolute.")
    output_path = output_path.resolve()
    configured_output_path = Path(configured_output_directory).expanduser()
    if not configured_output_path.is_absolute():
        configured_output_path = (Path.cwd() / configured_output_path).resolve()
    else:
        configured_output_path = configured_output_path.resolve()
    if output_path != configured_output_path:
        raise ValueError(
            "OUTPUT_DIR must point to the explicitly isolated mock-worker output directory."
        )
    try:
        output_path.relative_to(root)
    except ValueError as error:
        raise ValueError(
            "Mock worker output directory must be inside the dedicated .mock-worker directory."
        ) from error

    try:
        database_path.relative_to(output_path)
        output_overlaps_database = True
    except ValueError:
        output_overlaps_database = False
    if output_overlaps_database:
        raise ValueError(
            "Mock worker output directory must not contain or overlap its database."
        )

    return MockWorkerPaths(
        database_path=database_path,
        output_directory=output_path,
    )


def _ensure_mock_database_guard(engine, database_path: Path) -> None:
    if engine is None:
        raise ValueError("Mock worker database engine is not initialized.")
    resolved_engine_path = _sqlite_path(
        engine.url.render_as_string(hide_password=False),
        require_absolute=True,
    )
    if resolved_engine_path != database_path.resolve():
        raise ValueError(
            "The resolved database engine target does not match the isolated mock database."
        )

    existed_before_connect = database_path.is_file()
    if existed_before_connect:
        with engine.connect() as connection:
            table_exists = connection.exec_driver_sql(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
                (MOCK_WORKER_GUARD_TABLE,),
            ).first()
            if table_exists is None:
                raise ValueError(
                    "Existing database has no mock-worker isolation marker; refusing to use it."
                )
            marker = connection.exec_driver_sql(
                f"SELECT marker FROM {MOCK_WORKER_GUARD_TABLE} LIMIT 1"
            ).scalar_one_or_none()
            if marker != MOCK_WORKER_GUARD_VALUE:
                raise ValueError(
                    "Existing database has an invalid mock-worker isolation marker."
                )
        return

    database_path.parent.mkdir(parents=True, exist_ok=True)
    with engine.begin() as connection:
        connection.exec_driver_sql(
            f"CREATE TABLE {MOCK_WORKER_GUARD_TABLE} (marker TEXT NOT NULL)"
        )
        connection.exec_driver_sql(
            f"INSERT INTO {MOCK_WORKER_GUARD_TABLE} (marker) VALUES (?)",
            (MOCK_WORKER_GUARD_VALUE,),
        )


def _configuration_from_environment() -> MockWorkerPaths:
    if os.environ.get("VIDEO_PROVIDER", "").strip().lower() != "mock":
        raise ValueError(
            "Set VIDEO_PROVIDER=mock explicitly before starting the mock worker."
        )

    database_setting = os.environ.get("DATABASE_URL", "")
    output_setting = os.environ.get("OUTPUT_DIR", "")
    database_url = os.environ.get(MOCK_WORKER_DATABASE_ENV, "")
    output_directory = os.environ.get(MOCK_WORKER_OUTPUT_ENV, "")
    if not database_setting:
        raise ValueError("DATABASE_URL must explicitly target the mock database.")
    if not output_setting:
        raise ValueError("OUTPUT_DIR must explicitly target the mock output directory.")
    if not database_url:
        raise ValueError(f"{MOCK_WORKER_DATABASE_ENV} must be set explicitly.")
    if not output_directory:
        raise ValueError(f"{MOCK_WORKER_OUTPUT_ENV} must be set explicitly.")

    return validate_mock_worker_paths(
        database_url=database_url,
        configured_database_url=database_setting,
        output_directory=output_directory,
        configured_output_directory=output_setting,
        provider_mode=os.environ["VIDEO_PROVIDER"],
        isolation_root=Path.cwd() / ".mock-worker",
    )


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    paths = _configuration_from_environment()

    from backend.database import models  # noqa: F401
    from backend.database.connection import (
        SessionLocal,
        get_engine,
        init_db,
        reset_engine,
    )
    from backend.worker import VideoWorker
    from backend.worker_loop import WorkerLoop

    if _sqlite_path(settings.DATABASE_URL, require_absolute=False) != paths.database_path:
        raise ValueError("The application database engine is not the isolated mock database.")

    engine = get_engine()
    loop = None
    try:
        if (
            _sqlite_path(
                engine.url.render_as_string(hide_password=False),
                require_absolute=True,
            )
            != paths.database_path
        ):
            raise ValueError("The resolved database engine target is not the isolated mock database.")

        _ensure_mock_database_guard(engine, paths.database_path)
        init_db()
        worker = VideoWorker(db_factory=SessionLocal)
        loop = WorkerLoop(
            db_factory=SessionLocal,
            video_worker=worker,
            poll_interval=settings.WORKER_POLL_INTERVAL_SECONDS,
        )

        arguments = argparse.ArgumentParser()
        arguments.add_argument(
            "--once",
            action="store_true",
            help="Process at most one job from the isolated mock database, then exit.",
        )
        arguments.add_argument(
            "--initialize-only",
            action="store_true",
            help="Initialize/verify the isolated mock database without processing jobs.",
        )
        options = arguments.parse_args()

        if options.initialize_only:
            logger.info("Isolated mock-worker database initialized.")
            return
        if options.once:
            job = worker.process_next()
            if job is None:
                logger.info("No queued jobs in the isolated mock-worker database.")
            else:
                logger.info("Mock job %s finished with status %s.", job.id, job.status)
            return

        shutdown_event = threading.Event()

        def shutdown_handler(signum, frame):
            shutdown_event.set()

        signal.signal(signal.SIGINT, shutdown_handler)
        signal.signal(signal.SIGTERM, shutdown_handler)

        loop.start()
        logger.info(
            "Isolated mock worker started on poll interval %.2fs.",
            loop.poll_interval,
        )
        while not shutdown_event.is_set():
            shutdown_event.wait(0.25)
    finally:
        should_reset_engine = True
        try:
            if loop is not None:
                if loop.stop() is False:
                    should_reset_engine = False
                    logger.warning(
                        "Skipping engine reset because mock worker thread is still alive."
                    )
        finally:
            if should_reset_engine:
                reset_engine()
        logger.info("Isolated mock worker shutdown complete.")


if __name__ == "__main__":
    main()
