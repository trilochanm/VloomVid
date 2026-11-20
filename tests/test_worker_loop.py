
from pathlib import Path

from backend.models.video_job import JobStatus
from backend.services.job_manager import JobManager
from backend.worker import VideoWorker
from backend.worker_loop import WorkerLoop


class MockVideoService:
    def __init__(self, output_dir: Path):
        self.output_dir = output_dir
        self.calls = 0

    def generate(
        self,
        prompt: str,
        *,
        model,
        duration_seconds: float,
    ) -> str:
        self.calls += 1

        if not prompt.strip():
            raise ValueError("Video prompt cannot be empty.")

        self.output_dir.mkdir(parents=True, exist_ok=True)
        output_path = self.output_dir / "worker_loop_test.mp4"
        output_path.write_bytes(b"MOCK VIDEO OUTPUT")

        return str(output_path)


def test_worker_loop_processes_queued_job(db, tmp_path):
    job_manager = JobManager(db=db)

    job = job_manager.create_job(
        user_id="worker-loop-test-user",
        prompt="Create a cinematic promotional video.",
        provider="test-provider",
        model="test-model",
        duration_seconds=5,
    )

    assert job.status == JobStatus.QUEUED

    mock_service = MockVideoService(tmp_path / "outputs")

    worker = VideoWorker(
        db=db,
        video_service=mock_service,
        max_retries=0,
        retry_delay=0,
    )

    worker_loop = WorkerLoop(
        db=db,
        video_worker=worker,
        poll_interval=0,
    )

    result = worker_loop.run_once()

    assert result is not None
    assert result.id == job.id
    assert result.status == JobStatus.COMPLETED
    assert result.output_path is not None
    assert Path(result.output_path).is_file()
    assert mock_service.calls == 1

    # The test database contains no other queued jobs.
    assert worker_loop.run_once() is None
