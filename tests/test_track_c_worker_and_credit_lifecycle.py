"""Isolated regression tests for Phase 1B Track C1 — Worker Database Lifecycle.

All tests use disposable ``tmp_path`` SQLite databases, in-memory fixtures, or
mocks only. No test connects to or mutates any project database or backup file.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
from unittest.mock import MagicMock

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError, PendingRollbackError, ProgrammingError
from sqlalchemy.orm import sessionmaker

from backend.config import settings
from backend.database import connection as db_connection
from backend.database.connection import Base
from backend.database.models import VideoJobDB
from backend.database.repository import VideoJobRepository
from backend.mock_worker_entry import (
    MOCK_WORKER_DATABASE_ENV,
    MOCK_WORKER_GUARD_TABLE,
    MOCK_WORKER_GUARD_VALUE,
    MOCK_WORKER_OUTPUT_ENV,
    main as mock_worker_main,
)
from backend.models.video_job import JobStatus
from backend.providers.exceptions import VideoProviderTimeoutError
from backend.services.job_manager import JobManager
from backend.worker import VideoWorker, _model_for_job
import backend.worker_entry as worker_entry
from backend.worker_loop import WorkerLoop


class _TrackedSession:
    """Proxy around a real SQLAlchemy Session tracking open/close/rollback counts."""

    def __init__(self, inner, tracker: "_SessionTracker"):
        self._inner = inner
        self._tracker = tracker
        self.close_count = 0
        self.rollback_count = 0
        self.is_closed = False
        tracker.created.append(self)
        tracker.active.add(self)

    def rollback(self):
        self.rollback_count += 1
        return self._inner.rollback()

    def close(self):
        self.close_count += 1
        self.is_closed = True
        self._tracker.active.discard(self)
        return self._inner.close()

    def __getattr__(self, item):
        return getattr(self._inner, item)


class _SessionTracker:
    def __init__(self, base_factory):
        self._base_factory = base_factory
        self.created: list[_TrackedSession] = []
        self.active: set[_TrackedSession] = set()

    def __call__(self) -> _TrackedSession:
        return _TrackedSession(self._base_factory(), self)


def _build_isolated_sqlite_factory(tmp_path: Path, name: str = "track_c1.db"):
    db_path = (tmp_path / name).resolve()
    engine = create_engine(
        f"sqlite:///{db_path.as_posix()}",
        future=True,
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    return factory, engine, db_path


class _SpyVideoService:
    def __init__(
        self,
        output_dir: Path,
        *,
        on_generate=None,
        errors: list[Exception] | None = None,
    ):
        self.output_dir = output_dir
        self.on_generate = on_generate
        self.errors = list(errors or [])
        self.calls = 0

    def generate(self, prompt: str, *, model, duration_seconds: float) -> str:
        self.calls += 1
        if self.on_generate is not None:
            self.on_generate(self.calls)
        if self.errors:
            raise self.errors.pop(0)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        out = self.output_dir / f"video_{self.calls}.mp4"
        out.write_bytes(b"TRACK C1 VIDEO")
        return str(out)


# ---------------------------------------------------------------------------
# 1. Factory Session Ownership, Distinctness & Exact Single-Close
# ---------------------------------------------------------------------------


def test_factory_sessions_are_distinct_across_tasks_and_closed_once(tmp_path: Path):
    base_factory, engine, _ = _build_isolated_sqlite_factory(tmp_path)
    tracker = _SessionTracker(base_factory)
    try:
        seed_db = base_factory()
        try:
            manager = JobManager(seed_db)
            j1 = manager.create_job(
                user_id="user-c1",
                prompt="First job",
                provider="mock-provider",
                model="mock-model",
                duration_seconds=5,
            )
            j2 = manager.create_job(
                user_id="user-c1",
                prompt="Second job",
                provider="mock-provider",
                model="mock-model",
                duration_seconds=5,
            )
            seed_db.commit()
            id1, id2 = str(j1.id), str(j2.id)
        finally:
            seed_db.close()

        worker = VideoWorker(
            db_factory=tracker,
            video_service=_SpyVideoService(tmp_path / "outputs"),
            max_retries=0,
            retry_delay=0,
        )

        r1 = worker.process_next()
        r2 = worker.process_next()
        r3 = worker.process_next()

        assert r1 is not None and r1.id == id1 and r1.status == JobStatus.COMPLETED
        assert r2 is not None and r2.id == id2 and r2.status == JobStatus.COMPLETED
        assert r3 is None

        # Distinct session instances per operation (claim, phase1, complete for each job + empty poll)
        assert len(tracker.created) >= 7
        assert len({id(s) for s in tracker.created}) == len(tracker.created)
        assert tracker.active == set()
        assert all(s.close_count == 1 for s in tracker.created)
    finally:
        engine.dispose()


def test_caller_injected_session_remains_open_and_caller_owned(db, tmp_path: Path):
    close_calls = 0
    original_close = db.close

    def tracked_close():
        nonlocal close_calls
        close_calls += 1
        return original_close()

    db.close = tracked_close
    try:
        job = JobManager(db).create_job(
            user_id="caller-owned-user",
            prompt="Caller owned session test",
            provider="mock-provider",
            model="mock-model",
            duration_seconds=5,
        )

        worker = VideoWorker(
            db=db,
            video_service=_SpyVideoService(tmp_path / "outputs"),
            max_retries=0,
            retry_delay=0,
        )
        result = worker.process_next()

        assert result is not None
        assert result.id == job.id
        assert result.status == JobStatus.COMPLETED
        # VideoWorker must NEVER close a caller-owned injected session
        assert close_calls == 0
        # Caller can still query using its own session
        persisted = JobManager(db).get_job(job.id)
        assert persisted is not None and persisted.status == JobStatus.COMPLETED
    finally:
        db.close = original_close


# ---------------------------------------------------------------------------
# 2. Short-Lived Sessions Around External Video Generation
# ---------------------------------------------------------------------------


def test_no_open_db_session_or_transaction_during_video_generation(tmp_path: Path):
    base_factory, engine, _ = _build_isolated_sqlite_factory(tmp_path)
    tracker = _SessionTracker(base_factory)
    active_sessions_during_generate: list[int] = []
    closed_before_generate: list[int] = []

    def inspect_sessions_during_generate(_call_num: int):
        active_sessions_during_generate.append(len(tracker.active))
        closed_before_generate.append(sum(1 for s in tracker.created if s.is_closed))

    try:
        seed_db = base_factory()
        try:
            job = JobManager(seed_db).create_job(
                user_id="short-lived-user",
                prompt="Generate without holding DB session",
                provider="mock-provider",
                model="mock-model",
                duration_seconds=5,
            )
            seed_db.commit()
            job_id = str(job.id)
        finally:
            seed_db.close()

        worker = VideoWorker(
            db_factory=tracker,
            video_service=_SpyVideoService(
                tmp_path / "outputs",
                on_generate=inspect_sessions_during_generate,
            ),
            max_retries=0,
            retry_delay=0,
        )

        completed = worker.process_next()
        assert completed is not None
        assert completed.id == job_id
        assert completed.status == JobStatus.COMPLETED

        # Zero active DB sessions while video_service.generate() executed
        assert active_sessions_during_generate == [0]
        # Claim + Phase-1 sessions were already closed before generate() started
        assert closed_before_generate[0] >= 2
        assert tracker.active == set()
        assert all(s.close_count == 1 for s in tracker.created)
    finally:
        engine.dispose()


# ---------------------------------------------------------------------------
# 3. Rollback, Failure Recovery & PostgreSQL Aborted-Transaction Simulation
# ---------------------------------------------------------------------------


def test_failure_rolls_back_and_persists_failed_status_in_clean_session(tmp_path: Path):
    base_factory, engine, _ = _build_isolated_sqlite_factory(tmp_path)
    tracker = _SessionTracker(base_factory)
    try:
        seed_db = base_factory()
        try:
            job = JobManager(seed_db).create_job(
                user_id="fail-user",
                prompt="Will fail permanently",
                provider="mock-provider",
                model="mock-model",
                duration_seconds=5,
            )
            seed_db.commit()
            job_id = str(job.id)
        finally:
            seed_db.close()

        worker = VideoWorker(
            db_factory=tracker,
            video_service=_SpyVideoService(
                tmp_path / "outputs",
                errors=[RuntimeError("permanent provider failure")],
            ),
            max_retries=0,
            retry_delay=0,
        )

        failed = worker.process_next()
        assert failed is not None
        assert failed.id == job_id
        assert failed.status == JobStatus.FAILED
        assert "permanent provider failure" in (failed.error or "")
        assert tracker.active == set()
        assert all(s.close_count == 1 for s in tracker.created)
    finally:
        engine.dispose()


def test_retryable_failure_does_not_hold_session_during_retry_sleep(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    base_factory, engine, _ = _build_isolated_sqlite_factory(tmp_path)
    tracker = _SessionTracker(base_factory)
    active_during_sleep: list[int] = []

    def fake_sleep(_seconds: float):
        active_during_sleep.append(len(tracker.active))

    monkeypatch.setattr("backend.worker.time.sleep", fake_sleep)

    try:
        seed_db = base_factory()
        try:
            job = JobManager(seed_db).create_job(
                user_id="retry-user",
                prompt="Transient timeout then success",
                provider="mock-provider",
                model="mock-model",
                duration_seconds=5,
            )
            seed_db.commit()
        finally:
            seed_db.close()

        worker = VideoWorker(
            db_factory=tracker,
            video_service=_SpyVideoService(
                tmp_path / "outputs",
                errors=[VideoProviderTimeoutError("temporary timeout")],
            ),
            max_retries=1,
            retry_delay=0.5,
        )

        result = worker.process_next()
        assert result is not None
        assert result.status == JobStatus.COMPLETED
        assert active_during_sleep == [0]
        assert tracker.active == set()
        assert all(s.close_count == 1 for s in tracker.created)
    finally:
        engine.dispose()


def test_postgres_style_aborted_transaction_rolled_back_before_recovery(
    db, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """Simulate PostgreSQL's InFailedSqlTransaction / PendingRollbackError behavior.

    If complete_job() raises a DB error leaving the caller-owned session in an
    aborted transaction state, _session_scope() must roll back before the
    exception handler queries/fails the job.
    """
    job = JobManager(db).create_job(
        user_id="pg-abort-user",
        prompt="Simulate aborted transaction",
        provider="mock-provider",
        model="mock-model",
        duration_seconds=5,
    )

    aborted = {"flag": False}
    rollbacks = {"count": 0}
    real_execute = db.execute
    real_scalar = db.scalar
    real_rollback = db.rollback

    def guarded_execute(*args, **kwargs):
        if aborted["flag"]:
            raise PendingRollbackError("InFailedSqlTransaction: current transaction is aborted")
        return real_execute(*args, **kwargs)

    def guarded_scalar(*args, **kwargs):
        if aborted["flag"]:
            raise PendingRollbackError("InFailedSqlTransaction: current transaction is aborted")
        return real_scalar(*args, **kwargs)

    def tracked_rollback():
        rollbacks["count"] += 1
        aborted["flag"] = False
        return real_rollback()

    monkeypatch.setattr(db, "execute", guarded_execute)
    monkeypatch.setattr(db, "scalar", guarded_scalar)
    monkeypatch.setattr(db, "rollback", tracked_rollback)

    def failing_complete_job(self, *args, **kwargs):
        aborted["flag"] = True
        raise OperationalError("UPDATE video_jobs", {}, Exception("simulated db error"))

    monkeypatch.setattr(JobManager, "complete_job", failing_complete_job)

    worker = VideoWorker(
        db=db,
        video_service=_SpyVideoService(tmp_path / "outputs"),
        max_retries=0,
        retry_delay=0,
    )

    result = worker.process(job.id)
    assert result.status == JobStatus.FAILED
    assert rollbacks["count"] >= 1
    assert aborted["flag"] is False


def test_rollback_failure_does_not_mask_original_exception():
    class _BrokenSession:
        def __init__(self):
            self.closed = 0

        def rollback(self):
            raise RuntimeError("rollback failed")

        def close(self):
            self.closed += 1

    broken = _BrokenSession()
    worker = VideoWorker(db_factory=lambda: broken, max_retries=0, retry_delay=0)

    with pytest.raises(ValueError, match="original processing error"):
        with worker._session_scope():
            raise ValueError("original processing error")

    assert broken.closed == 1


# ---------------------------------------------------------------------------
# 4. recover_stale_jobs() Independent Session & Cleanup
# ---------------------------------------------------------------------------


def test_recover_stale_jobs_uses_own_session_and_closes_once(tmp_path: Path):
    base_factory, engine, _ = _build_isolated_sqlite_factory(tmp_path)
    tracker = _SessionTracker(base_factory)
    try:
        seed_db = base_factory()
        try:
            repo = VideoJobRepository(seed_db)
            stale = repo.create(
                job_id="stale-job-c1",
                user_id="stale-user",
                prompt="Stale job",
                provider="mock-provider",
                model="mock-model",
                duration_seconds=5,
                status="processing",
            )
            stale.started_at = datetime.now(timezone.utc) - timedelta(hours=2)
            seed_db.commit()
        finally:
            seed_db.close()

        worker = VideoWorker(
            db_factory=tracker,
            video_service=_SpyVideoService(tmp_path / "outputs"),
        )
        recovered_1 = worker.recover_stale_jobs(timeout_seconds=60)
        recovered_2 = worker.recover_stale_jobs(timeout_seconds=60)

        assert recovered_1 == ["stale-job-c1"]
        assert recovered_2 == []
        assert len(tracker.created) == 2
        assert tracker.created[0] is not tracker.created[1]
        assert tracker.active == set()
        assert all(s.close_count == 1 for s in tracker.created)
    finally:
        engine.dispose()


# ---------------------------------------------------------------------------
# 5. WorkerLoop Configuration & Factory Support
# ---------------------------------------------------------------------------


def test_worker_loop_factory_only_and_poll_interval_defaults(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    base_factory, engine, _ = _build_isolated_sqlite_factory(tmp_path)
    monkeypatch.setattr(settings, "WORKER_POLL_INTERVAL_SECONDS", 3.5)
    try:
        # Works without positional db and with poll_interval=None
        loop_default = WorkerLoop(db_factory=base_factory, poll_interval=None)
        assert loop_default.poll_interval == 3.5
        assert loop_default.worker._owns_session is True
        assert loop_default.worker.db is None

        # poll_interval=0 remains valid
        loop_zero = WorkerLoop(db_factory=base_factory, poll_interval=0)
        assert loop_zero.poll_interval == 0.0

        # Negative poll_interval raises ValueError
        with pytest.raises(ValueError, match="poll_interval cannot be negative"):
            WorkerLoop(db_factory=base_factory, poll_interval=-0.25)
    finally:
        engine.dispose()


# ---------------------------------------------------------------------------
# 6. Production Entrypoint (worker_entry.py) & Shutdown Safety
# ---------------------------------------------------------------------------


def test_worker_entry_does_not_call_init_db_or_create_all_and_resets_engine_on_failure(
    monkeypatch: pytest.MonkeyPatch,
):
    create_all_mock = MagicMock()
    monkeypatch.setattr(Base.metadata, "create_all", create_all_mock)
    assert not hasattr(worker_entry, "init_db")

    calls: list[object] = []

    class _FailingLoop:
        def __init__(self, *, db_factory, video_worker, poll_interval):
            self.poll_interval = poll_interval
            calls.append(("loop.init", db_factory, video_worker))

        def start(self):
            calls.append("loop.start")
            raise RuntimeError("startup failure")

        def stop(self):
            calls.append("loop.stop")

    fake_factory = object()
    fake_worker = object()
    monkeypatch.setattr(worker_entry, "SessionLocal", fake_factory)
    monkeypatch.setattr(
        worker_entry,
        "VideoWorker",
        lambda *, db_factory: calls.append(("worker.init", db_factory)) or fake_worker,
    )
    monkeypatch.setattr(worker_entry, "WorkerLoop", _FailingLoop)
    monkeypatch.setattr(worker_entry, "reset_engine", lambda: calls.append("reset_engine"))
    monkeypatch.setattr(worker_entry.signal, "signal", lambda *args: None)

    with pytest.raises(RuntimeError, match="startup failure"):
        worker_entry.main()

    create_all_mock.assert_not_called()
    assert ("worker.init", fake_factory) in calls
    assert ("loop.init", fake_factory, fake_worker) in calls
    assert "loop.stop" in calls
    assert "reset_engine" in calls


# ---------------------------------------------------------------------------
# 7. Mock Worker Entrypoint — Independent Factory Sessions & Safety Guards
# ---------------------------------------------------------------------------


def test_mock_worker_main_uses_factory_sessions_and_preserves_isolation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    db_connection.reset_engine()
    mock_root = tmp_path / ".mock-worker"
    database_path = (mock_root / "track_c1_mock.db").resolve()
    output_path = (mock_root / "outputs").resolve()
    database_url = f"sqlite:///{database_path.as_posix()}"

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("VIDEO_PROVIDER", "mock")
    monkeypatch.setenv("DATABASE_URL", database_url)
    monkeypatch.setenv("OUTPUT_DIR", str(output_path))
    monkeypatch.setenv(MOCK_WORKER_DATABASE_ENV, database_url)
    monkeypatch.setenv(MOCK_WORKER_OUTPUT_ENV, str(output_path))
    monkeypatch.setattr(settings, "DATABASE_URL", database_url)
    monkeypatch.setattr(sys, "argv", ["mock_worker_entry", "--once"])

    created_sessions: list[object] = []
    real_session_local = db_connection.SessionLocal

    def counting_session_local():
        sess = real_session_local()
        created_sessions.append(sess)
        return sess

    monkeypatch.setattr(db_connection, "SessionLocal", counting_session_local)

    try:
        mock_worker_main()

        # Isolated DB created, guard table present, session created via factory, engine reset
        assert database_path.is_file()
        assert len(created_sessions) >= 1
        assert db_connection.engine is None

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


# ---------------------------------------------------------------------------
# 8. Shutdown Resilience (H1, M1, M3) & _model_for_job Rollback (M2)
# ---------------------------------------------------------------------------


def test_worker_entry_resets_engine_when_worker_loop_construction_fails(
    monkeypatch: pytest.MonkeyPatch,
):
    calls: list[str] = []
    monkeypatch.setattr(worker_entry, "VideoWorker", lambda *, db_factory: object())

    def failing_loop(**kwargs):
        calls.append("loop.init")
        raise ValueError("bad loop configuration")

    monkeypatch.setattr(worker_entry, "WorkerLoop", failing_loop)
    monkeypatch.setattr(worker_entry, "reset_engine", lambda: calls.append("reset_engine"))

    with pytest.raises(ValueError, match="bad loop configuration"):
        worker_entry.main()

    assert calls == ["loop.init", "reset_engine"]


def test_worker_entry_resets_engine_even_when_loop_stop_raises(
    monkeypatch: pytest.MonkeyPatch,
):
    calls: list[str] = []

    class _Event:
        def is_set(self):
            return True

        def wait(self, timeout):
            return True

    class _LoopRaisingOnStop:
        def __init__(self, *, db_factory, video_worker, poll_interval):
            self.poll_interval = poll_interval

        def start(self):
            calls.append("loop.start")

        def stop(self):
            calls.append("loop.stop")
            raise RuntimeError("stop failed")

    monkeypatch.setattr(worker_entry, "VideoWorker", lambda *, db_factory: object())
    monkeypatch.setattr(worker_entry, "WorkerLoop", _LoopRaisingOnStop)
    monkeypatch.setattr(worker_entry, "reset_engine", lambda: calls.append("reset_engine"))
    monkeypatch.setattr(worker_entry.threading, "Event", _Event)
    monkeypatch.setattr(worker_entry.signal, "signal", lambda *args: None)

    with pytest.raises(RuntimeError, match="stop failed"):
        worker_entry.main()

    assert calls == ["loop.start", "loop.stop", "reset_engine"]


def test_mock_worker_entry_resets_engine_even_when_loop_stop_raises(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    db_connection.reset_engine()
    mock_root = tmp_path / ".mock-worker"
    database_path = (mock_root / "stop_raises_mock.db").resolve()
    output_path = (mock_root / "outputs").resolve()
    database_url = f"sqlite:///{database_path.as_posix()}"

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("VIDEO_PROVIDER", "mock")
    monkeypatch.setenv("DATABASE_URL", database_url)
    monkeypatch.setenv("OUTPUT_DIR", str(output_path))
    monkeypatch.setenv(MOCK_WORKER_DATABASE_ENV, database_url)
    monkeypatch.setenv(MOCK_WORKER_OUTPUT_ENV, str(output_path))
    monkeypatch.setattr(settings, "DATABASE_URL", database_url)
    monkeypatch.setattr(sys, "argv", ["mock_worker_entry"])

    calls: list[str] = []

    class _Event:
        def is_set(self):
            return True

        def wait(self, timeout):
            return True

    class _MockLoopRaisingOnStop:
        def __init__(self, *, db_factory, video_worker, poll_interval):
            self.poll_interval = poll_interval

        def start(self):
            calls.append("loop.start")

        def stop(self):
            calls.append("loop.stop")
            raise RuntimeError("mock stop failed")

    real_reset = db_connection.reset_engine

    def tracked_reset():
        calls.append("reset_engine")
        real_reset()

    monkeypatch.setattr("backend.worker_loop.WorkerLoop", _MockLoopRaisingOnStop)
    monkeypatch.setattr(db_connection, "reset_engine", tracked_reset)
    monkeypatch.setattr("backend.mock_worker_entry.threading.Event", _Event)
    monkeypatch.setattr("backend.mock_worker_entry.signal.signal", lambda *args: None)

    try:
        with pytest.raises(RuntimeError, match="mock stop failed"):
            mock_worker_main()

        assert calls == ["loop.start", "loop.stop", "reset_engine"]
        assert db_connection.engine is None
    finally:
        real_reset()


def test_worker_entry_signal_handler_only_sets_event_and_stops_loop_once(
    monkeypatch: pytest.MonkeyPatch,
):
    registered_handlers: dict[int, object] = {}
    stop_calls: list[str] = []

    class _SignalingEvent:
        def __init__(self):
            self._set = False

        def set(self):
            self._set = True

        def is_set(self):
            return self._set

        def wait(self, timeout):
            # Invoke captured SIGTERM handler during wait; must NOT call loop.stop()
            handler = registered_handlers[worker_entry.signal.SIGTERM]
            handler(worker_entry.signal.SIGTERM, None)
            assert stop_calls == []
            return True

    class _SpyLoop:
        def __init__(self, *, db_factory, video_worker, poll_interval):
            self.poll_interval = poll_interval

        def start(self):
            return None

        def stop(self):
            stop_calls.append("loop.stop")
            return True

    monkeypatch.setattr(worker_entry, "VideoWorker", lambda *, db_factory: object())
    monkeypatch.setattr(worker_entry, "WorkerLoop", _SpyLoop)
    monkeypatch.setattr(worker_entry, "reset_engine", lambda: None)
    monkeypatch.setattr(worker_entry.threading, "Event", _SignalingEvent)
    monkeypatch.setattr(
        worker_entry.signal,
        "signal",
        lambda signum, handler: registered_handlers.__setitem__(signum, handler),
    )

    worker_entry.main()

    assert stop_calls == ["loop.stop"]


def test_worker_loop_stop_returns_false_and_skips_engine_reset_when_thread_alive(
    monkeypatch: pytest.MonkeyPatch,
):
    # 1. WorkerLoop.stop() returns False if thread is still alive after bounded join
    fake_thread = MagicMock()
    fake_thread.is_alive.return_value = True
    loop = WorkerLoop(db_factory=lambda: MagicMock(), poll_interval=0)
    loop._thread = fake_thread

    assert loop.stop() is False
    fake_thread.join.assert_called_once_with(timeout=5.0)

    # 2. worker_entry.main() skips reset_engine() when loop.stop() returns False
    reset_calls: list[str] = []

    class _Event:
        def is_set(self):
            return True

        def wait(self, timeout):
            return True

    class _StillAliveLoop:
        def __init__(self, *, db_factory, video_worker, poll_interval):
            self.poll_interval = poll_interval

        def start(self):
            return None

        def stop(self):
            return False

    monkeypatch.setattr(worker_entry, "VideoWorker", lambda *, db_factory: object())
    monkeypatch.setattr(worker_entry, "WorkerLoop", _StillAliveLoop)
    monkeypatch.setattr(worker_entry, "reset_engine", lambda: reset_calls.append("reset_engine"))
    monkeypatch.setattr(worker_entry.threading, "Event", _Event)
    monkeypatch.setattr(worker_entry.signal, "signal", lambda *args: None)

    worker_entry.main()

    assert reset_calls == []


def test_model_for_job_missing_managed_table_rolls_back_aborted_transaction_without_closing(
    db, monkeypatch: pytest.MonkeyPatch
):
    aborted = {"flag": False}
    rollbacks = {"count": 0}
    closes = {"count": 0}
    real_execute = db.execute
    real_rollback = db.rollback
    real_close = db.close

    def failing_scalar(_stmt):
        aborted["flag"] = True
        raise ProgrammingError(
            "SELECT * FROM managed_video_models",
            {},
            Exception('relation "managed_video_models" does not exist'),
        )

    def guarded_execute(*args, **kwargs):
        if aborted["flag"]:
            raise PendingRollbackError("InFailedSqlTransaction")
        return real_execute(*args, **kwargs)

    def tracked_rollback():
        rollbacks["count"] += 1
        aborted["flag"] = False
        return real_rollback()

    def tracked_close():
        closes["count"] += 1
        return real_close()

    monkeypatch.setattr(db, "scalar", failing_scalar)
    monkeypatch.setattr(db, "execute", guarded_execute)
    monkeypatch.setattr(db, "rollback", tracked_rollback)
    monkeypatch.setattr(db, "close", tracked_close)

    fallback_model = _model_for_job(
        provider="fal",
        model_id="unregistered-custom-model",
        db=db,
    )

    assert fallback_model.name == "unregistered-custom-model"
    assert fallback_model.provider == "fal"
    assert rollbacks["count"] == 1
    assert closes["count"] == 0
    assert aborted["flag"] is False
    # Subsequent database query on the same caller-owned session succeeds cleanly
    assert db.execute(text("SELECT 1")).scalar_one() == 1
