from uuid import uuid4

from backend.models.video_job import JobStatus
from backend.services.job_manager import JobManager


def test_job_lifecycle_uses_isolated_database(db):
    manager = JobManager(db)
    user_id = f"job-manager-test-user-{uuid4()}"

    job = manager.create_job(
        user_id=user_id,
        prompt="A cinematic promotional video for a premium coffee brand.",
        provider="huggingface",
        model="Wan-AI/Wan2.2-TI2V-5B",
        duration_seconds=10,
    )

    assert job.status == JobStatus.QUEUED

    retrieved = manager.get_job(job.id)
    assert retrieved is not None
    assert retrieved.id == job.id
    assert retrieved.prompt == job.prompt

    queued_job = manager.get_next_queued_job()
    assert queued_job is not None
    assert queued_job.status == JobStatus.QUEUED

    stored_job = manager.get_job(job.id)
    assert stored_job is not None
    assert stored_job.id == job.id
    assert stored_job.status == JobStatus.QUEUED

    job = manager.start_job(job.id)
    assert job.status == JobStatus.PROCESSING
    assert job.started_at is not None

    job = manager.complete_job(
        job.id,
        "outputs/test_video.mp4",
    )
    assert job.status == JobStatus.COMPLETED
    assert job.output_path == "outputs/test_video.mp4"
    assert job.completed_at is not None

    retrieved = manager.get_job(job.id)
    assert retrieved is not None
    assert retrieved.status == JobStatus.COMPLETED
    assert retrieved.output_path == "outputs/test_video.mp4"

    failed_job = manager.create_job(
        user_id=user_id,
        prompt="A video that fails.",
        provider="huggingface",
        model="Wan-AI/Wan2.2-TI2V-5B",
        duration_seconds=10,
    )
    assert failed_job.status == JobStatus.QUEUED

    failed_job = manager.fail_job(
        failed_job.id,
        "Simulated video provider failure.",
    )
    assert failed_job.status == JobStatus.FAILED
    assert failed_job.error == "Simulated video provider failure."
    assert failed_job.completed_at is not None

    assert manager.delete_job(job.id) is True
    assert manager.delete_job(failed_job.id) is True
