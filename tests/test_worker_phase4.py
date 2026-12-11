import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.api.app import app
import backend.worker_entry as worker_entry
from backend.database.connection import Base
from backend.database.repository import VideoJobRepository
from backend.models.video_job import JobStatus
from backend.services.job_manager import JobManager
from backend.worker import VideoWorker
from backend.worker_loop import WorkerLoop

client = TestClient(app)


class MockVideoService:
    def __init__(self, output_dir: Path):
        self.output_dir = output_dir

    def generate(
        self,
        prompt: str,
        *,
        model,
        duration_seconds: float,
    ) -> str:
        self.output_dir.mkdir(parents=True, exist_ok=True)
        output_path = self.output_dir / "phase4_worker_test.mp4"
        output_path.write_bytes(b"PHASE4 MOCK VIDEO")
        return str(output_path)


def build_sqlite_session_factory(tmp_path):
    db_path = tmp_path / "phase4_worker.db"
    engine = create_engine(
        f"sqlite:///{db_path}",
        future=True,
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
    )
    return session_factory, engine


def test_worker_loop_starts_and_stops_cleanly(tmp_path):
    session_factory, engine = build_sqlite_session_factory(tmp_path)
    db = session_factory()
    try:
        job_manager = JobManager(db)
        job = job_manager.create_job(
            user_id="phase4-worker-user",
            prompt="Create a clean deployment worker loop test.",
            provider="mock-provider",
            model="mock-model",
            duration_seconds=5,
        )
        db.commit()
        job_id = str(job.id)

        worker = VideoWorker(
            db=db,
            db_factory=session_factory,
            video_service=MockVideoService(tmp_path / "outputs"),
            max_retries=0,
            retry_delay=0,
        )
        loop = WorkerLoop(
            db=db,
            db_factory=session_factory,
            video_worker=worker,
            poll_interval=0.01,
        )

        db.close()
        read_db = session_factory()
        read_job_manager = JobManager(read_db)

        thread = loop.start()
        assert thread is not None
        assert thread.is_alive()

        deadline = time.monotonic() + 3.0
        persisted_job = None
        while time.monotonic() < deadline:
            read_db.expire_all()
            persisted_job = read_job_manager.get_job(job_id)
            if (
                persisted_job is not None
                and persisted_job.status == JobStatus.COMPLETED
            ):
                break
            time.sleep(0.01)

        loop.stop()
        assert loop.is_running is False
        assert persisted_job is not None
        assert persisted_job.status == JobStatus.COMPLETED
        assert persisted_job.output_path is not None
        output_path = Path(persisted_job.output_path)
        assert output_path.is_file()
        assert output_path.read_bytes() == b"PHASE4 MOCK VIDEO"
    finally:
        if 'read_db' in locals():
            read_db.close()
        db.close()
        engine.dispose()


def test_worker_entry_main_starts_loop_and_shuts_down_cleanly(monkeypatch):
    calls = []

    class MockEvent:
        def __init__(self):
            self.is_set_value = False

        def is_set(self):
            return self.is_set_value

        def wait(self, timeout):
            self.is_set_value = True
            return True

    class MockWorkerLoop:
        def __init__(self, *, db_factory, video_worker, poll_interval):
            self.poll_interval = poll_interval
            calls.append(("loop.init", db_factory, video_worker, poll_interval))

        def start(self):
            calls.append("loop.start")

        def stop(self):
            calls.append("loop.stop")

    mock_worker = object()
    mock_session_factory = object()
    assert not hasattr(worker_entry, "init_db")
    monkeypatch.setattr(worker_entry, "SessionLocal", mock_session_factory)
    monkeypatch.setattr(worker_entry, "reset_engine", lambda: calls.append("reset_engine"))
    monkeypatch.setattr(
        worker_entry,
        "VideoWorker",
        lambda *, db_factory: calls.append(("worker.init", db_factory)) or mock_worker,
    )
    monkeypatch.setattr(worker_entry, "WorkerLoop", MockWorkerLoop)
    monkeypatch.setattr(worker_entry.threading, "Event", MockEvent)
    monkeypatch.setattr(
        worker_entry.signal,
        "signal",
        lambda signum, handler: calls.append(("signal", signum)),
    )

    worker_entry.main()

    assert calls[:2] == [
        ("worker.init", mock_session_factory),
        ("loop.init", mock_session_factory, mock_worker, worker_entry.settings.WORKER_POLL_INTERVAL_SECONDS),
    ]
    assert calls.count("loop.start") == 1
    assert calls.count("loop.stop") == 1
    assert calls.count("reset_engine") == 1
    assert ("signal", worker_entry.signal.SIGINT) in calls
    assert ("signal", worker_entry.signal.SIGTERM) in calls


def test_sqlite_claim_next_queued_job_is_atomic(tmp_path):
    session_factory, engine = build_sqlite_session_factory(tmp_path)
    db = session_factory()
    try:
        repository = VideoJobRepository(db)
        processing_job = repository.create(
            job_id="phase4-already-processing-job",
            user_id="phase4-claim-user",
            prompt="Already processing",
            provider="mock-provider",
            model="mock-model",
            duration_seconds=5,
            status="processing",
        )
        processing_job.started_at = datetime.now(timezone.utc) + timedelta(days=1)
        expected_job_ids = {
            "phase4-claim-job-one",
            "phase4-claim-job-two",
        }
        for job_id in expected_job_ids:
            repository.create(
                job_id=job_id,
                user_id="phase4-claim-user",
                prompt="Claim test prompt",
                provider="mock-provider",
                model="mock-model",
                duration_seconds=5,
            )
        db.commit()

        barrier = threading.Barrier(2)
        results = []
        errors = []

        def claim_once():
            local_db = session_factory()
            try:
                barrier.wait()
                claimed = VideoJobRepository(local_db).claim_next_queued_job()
                results.append(claimed.id if claimed is not None else None)
            except Exception as error:
                errors.append(error)
            finally:
                local_db.close()

        first = threading.Thread(target=claim_once)
        second = threading.Thread(target=claim_once)
        first.start()
        second.start()
        first.join()
        second.join()

        assert errors == []
        assert set(results) == expected_job_ids
        assert len(results) == len(expected_job_ids)
        assert len(set(results)) == len(expected_job_ids)
    finally:
        db.close()
        engine.dispose()


def test_health_endpoints_report_database_ready(monkeypatch, tmp_path):
    session_factory, engine = build_sqlite_session_factory(tmp_path)
    monkeypatch.setattr("backend.api.app.SessionLocal", session_factory)

    try:
        ready_response = client.get("/api/v1/health/ready")
        health_response = client.get("/api/v1/health")

        assert ready_response.status_code == 200
        assert ready_response.json() == {
            "status": "ok",
            "service": "ai-video-generator",
            "database": "ready",
        }
        assert health_response.status_code == 200
        assert health_response.json() == {
            "status": "ok",
            "service": "ai-video-generator",
            "db": "ready",
        }
    finally:
        engine.dispose()


def test_health_endpoints_return_503_when_db_is_unavailable(monkeypatch):
    class BrokenSession:
        def execute(self, *args, **kwargs):
            raise RuntimeError("database unavailable")

        def close(self):
            return None

    broken_factory = lambda: BrokenSession()
    monkeypatch.setattr("backend.api.app.SessionLocal", broken_factory)

    ready_response = client.get("/api/v1/health/ready")
    health_response = client.get("/api/v1/health")

    assert ready_response.status_code == 503
    assert ready_response.json() == {
        "status": "error",
        "service": "ai-video-generator",
        "database": "unavailable",
    }
    assert health_response.status_code == 503
    assert health_response.json() == {
        "status": "error",
        "service": "ai-video-generator",
        "db": "unavailable",
    }
