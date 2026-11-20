
from pathlib import Path

from backend.models.video_job import JobStatus
from backend.services.job_manager import JobManager
from backend.worker import VideoWorker


class LifecycleMockVideoService:
    def __init__(self, output_dir: Path):
        self.output_dir = output_dir
        self.attempts = 0

    def generate(
        self,
        prompt: str,
        *,
        model,
        duration_seconds: float,
    ) -> str:
        self.attempts += 1
        assert prompt.strip()

        self.output_dir.mkdir(parents=True, exist_ok=True)
        output_path = self.output_dir / "lifecycle_mock.mp4"
        output_path.write_bytes(b"MOCK VIDEO OUTPUT")
        return str(output_path)


def test_worker_lifecycle(db, tmp_path):
    """Verify queued job processing and database persistence."""
    job_manager = JobManager(db=db)

    job = job_manager.create_job(
        user_id="lifecycle-test-user",
        prompt="Create a cinematic coffee advertisement.",
        provider="test-provider",
        model="test-model",
        duration_seconds=5,
    )

    assert job.status == "queued"

    video_service = LifecycleMockVideoService(
        output_dir=tmp_path / "outputs"
    )

    worker = VideoWorker(
        db=db,
        video_service=video_service,
        max_retries=0,
        retry_delay=0,
    )

    result = worker.process(job.id)

    assert result.id == job.id
    assert result.status == JobStatus.COMPLETED
    assert result.started_at is not None
    assert result.completed_at is not None
    assert result.output_path is not None
    assert Path(result.output_path).is_file()
    assert video_service.attempts == 1

    persisted_job = job_manager.get_job(job.id)

    assert persisted_job is not None
    assert persisted_job.status == "completed"
    assert persisted_job.output_path == result.output_path
    assert persisted_job.started_at is not None
    assert persisted_job.completed_at is not None
