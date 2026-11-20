from pathlib import Path

from backend.database.connection import (
    SessionLocal,
    init_db,
)
from backend.services.job_manager import JobManager
from backend.worker import VideoWorker


class MockVideoService:
    """
    Mock video service.

    Prevents this integration test from calling
    the real Hugging Face provider.
    """

    def generate(
        self,
        prompt: str,
        *,
        model,
        duration_seconds: float,
    ) -> str:

        output_dir = Path("outputs")

        output_dir.mkdir(
            parents=True,
            exist_ok=True,
        )

        output_path = (
            output_dir / "api_worker_test.mp4"
        )

        output_path.write_bytes(
            b"MOCK API WORKER VIDEO"
        )

        return str(output_path)


def main():

    print()
    print("==============================")
    print("API → WORKER INTEGRATION TEST")
    print("==============================")

    # ---------------------------------
    # Initialize database
    # ---------------------------------

    init_db()

    print("Database initialized.")

    db = SessionLocal()

    print("Database session created.")

    try:

        # ---------------------------------
        # Create dependencies
        # ---------------------------------

        job_manager = JobManager(db)

        worker = VideoWorker(
            db=db,
            video_service=MockVideoService(),
        )

        print("Worker initialized.")

        # ---------------------------------
        # Create API-style job
        # ---------------------------------

        job = job_manager.create_job(
            prompt=(
                "A cinematic promotional video "
                "for a modern moving company."
            )
        )

        print(
            f"Created job: {job.id}"
        )

        assert job.status.value == "queued"

        # ---------------------------------
        # Worker picks queued job
        # ---------------------------------

        queued_job = (
            job_manager.get_next_queued_job()
        )

        assert queued_job is not None

        assert (
            queued_job.status.value
            == "queued"
        )

        print(
            f"Queued job found: "
            f"{queued_job.id}"
        )

        # ---------------------------------
        # Verify our created job
        # ---------------------------------

        stored_before_processing = (
            job_manager.get_job(
                job.id
            )
        )

        assert stored_before_processing is not None

        assert (
            stored_before_processing.status.value
            == "queued"
        )

        print(
            f"Created job confirmed queued: "
            f"{job.id}"
        )


        # ---------------------------------
        # Worker processes job
        # ---------------------------------

        result = worker.process(
            job.id
        )

        print(
            f"Final status: "
            f"{result.status.value}"
        )

        print(
            f"Output: "
            f"{result.output_path}"
        )

        # ---------------------------------
        # Verify completion
        # ---------------------------------

        assert (
            result.status.value
            == "completed"
        )

        assert (
            result.output_path
            is not None
        )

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

        # ---------------------------------
        # Verify database persistence
        # ---------------------------------

        stored_job = (
            job_manager.get_job(
                job.id
            )
        )

        assert stored_job is not None

        assert (
            stored_job.status.value
            == "completed"
        )

        assert (
            stored_job.output_path
            == result.output_path
        )

        print(
            "Database persistence verified."
        )

        print()
        print("==============================")
        print(
            "API → WORKER INTEGRATION "
            "TEST SUCCESSFUL"
        )
        print("==============================")

    finally:

        db.close()


if __name__ == "__main__":
    main()