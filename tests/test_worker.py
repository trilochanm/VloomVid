from pathlib import Path

from backend.database.connection import (
    SessionLocal,
    init_db,
)
from backend.models.video_job import JobStatus
from backend.services.job_manager import JobManager
from backend.worker import VideoWorker


class MockVideoService:
    """
    Mock video service for worker testing.

    Prevents the test from calling a real
    video-generation provider.
    """

    def generate(
        self,
        prompt: str,
        *,
        model,
        duration_seconds: float,
    ) -> str:

        if not prompt.strip():
            raise ValueError(
                "Video prompt cannot be empty."
            )

        output_dir = Path("outputs")

        output_dir.mkdir(
            parents=True,
            exist_ok=True,
        )

        output_path = (
            output_dir / "mock_test_video.mp4"
        )

        # Create placeholder video output.
        output_path.write_bytes(
            b"MOCK VIDEO OUTPUT"
        )

        return str(output_path)


def main():

    print()
    print("==============================")
    print("WORKER TEST")
    print("==============================")

    db = None

    try:

        # =================================
        # DATABASE
        # =================================

        init_db()

        print("Database initialized.")

        db = SessionLocal()

        print("Database session created.")

        # =================================
        # JOB MANAGER
        # =================================

        job_manager = JobManager(
            db=db
        )

        # =================================
        # MOCK VIDEO SERVICE
        # =================================

        mock_video_service = (
            MockVideoService()
        )

        # =================================
        # VIDEO WORKER
        # =================================

        worker = VideoWorker(
            db=db,
            video_service=mock_video_service,
            max_retries=2,
            retry_delay=0,
        )

        print("Video worker initialized.")

        # =================================
        # CREATE JOB
        # =================================

        prompt = (
            "Create a cinematic promotional video "
            "showing a modern family moving into "
            "a new home, with professional movers "
            "carefully handling furniture and boxes."
        )

        job = job_manager.create_job(
            prompt=prompt
        )

        print(
            f"Created job: {job.id}"
        )

        # =================================
        # VERIFY QUEUED
        # =================================

        assert (
            job.status
            == JobStatus.QUEUED
        )

        print(
            "Initial status: "
            f"{job.status.value}"
        )

        # =================================
        # PROCESS JOB
        # =================================

        result = worker.process(
            job.id
        )

        # =================================
        # DISPLAY RESULT
        # =================================

        print(
            "Final status: "
            f"{result.status.value}"
        )

        print(
            "Output: "
            f"{result.output_path}"
        )

        # =================================
        # VERIFY COMPLETED
        # =================================

        assert (
            result.status
            == JobStatus.COMPLETED
        )

        assert (
            result.output_path
            is not None
        )

        # =================================
        # VERIFY OUTPUT FILE
        # =================================

        output_file = Path(
            result.output_path
        )

        assert output_file.exists()

        assert (
            output_file.stat().st_size
            > 0
        )

        print(
            "Output file verified."
        )

        # =================================
        # VERIFY TIMESTAMPS
        # =================================

        assert (
            result.started_at
            is not None
        )

        assert (
            result.completed_at
            is not None
        )

        print(
            "Timestamps verified."
        )

        # =================================
        # VERIFY DATABASE
        # =================================

        stored_job = (
            job_manager.get_job(
                job.id
            )
        )

        assert stored_job is not None

        assert (
            stored_job.id
            == job.id
        )

        assert (
            stored_job.status
            == JobStatus.COMPLETED
        )

        assert (
            stored_job.output_path
            == result.output_path
        )

        print(
            "Database persistence verified."
        )

        # =================================
        # VERIFY PROCESS_NEXT
        # =================================

        next_job = (
            worker.process_next()
        )

        assert next_job is None

        print(
            "Queue check verified."
        )

        # =================================
        # SUCCESS
        # =================================

        print()
        print("==============================")
        print("WORKER TEST SUCCESSFUL")
        print("==============================")

    finally:

        if db is not None:
            db.close()


if __name__ == "__main__":
    main()