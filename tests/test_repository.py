from backend.database.connection import (
    SessionLocal,
    init_db,
)

from backend.database.repository import (
    VideoJobRepository,
)


TEST_USER_ID = "ce2b7ae6-aa80-4c56-a59f-b84483dd004b"


def main():

    print()
    print("==============================")
    print("REPOSITORY TEST")
    print("==============================")

    init_db()

    db = SessionLocal()

    repository = VideoJobRepository(db)

    job_id = "repository_test_001"

    try:

        # ---------------------------------
        # CREATE
        # ---------------------------------

        job = repository.create(
            job_id=job_id,
            user_id=TEST_USER_ID,
            prompt="A cinematic sunset over Bhubaneswar",
            provider="huggingface",
            model="Wan-AI/Wan2.2-TI2V-5B",
            duration_seconds=10,
            
        )

        print(
            f"Created job: {job.id}"
        )

        assert job.id == job_id
        assert job.user_id == TEST_USER_ID
        assert job.status == "queued"

        print(
            f"Job owner: {job.user_id}"
        )

        # ---------------------------------
        # GET
        # ---------------------------------

        retrieved = repository.get(
            job_id
        )

        assert retrieved is not None
        assert retrieved.id == job_id
        assert retrieved.user_id == TEST_USER_ID

        print(
            f"Retrieved job: {retrieved.id}"
        )

        print(
            f"Verified owner: {retrieved.user_id}"
        )

        # ---------------------------------
        # GET FOR USER
        # ---------------------------------

        owned_job = repository.get_for_user(
            job_id=job_id,
            user_id=TEST_USER_ID,
        )

        assert owned_job is not None
        assert owned_job.id == job_id
        assert owned_job.user_id == TEST_USER_ID

        print("User ownership verified.")

        # ---------------------------------
        # PROCESSING
        # ---------------------------------

        repository.mark_processing(
            job_id
        )

        processing_job = repository.get(
            job_id
        )

        assert processing_job.status == "processing"
        assert processing_job.started_at is not None

        print("Job marked processing.")

        # ---------------------------------
        # COMPLETED
        # ---------------------------------

        repository.mark_completed(
            job_id,
            "outputs/repository_test.mp4",
        )

        completed_job = repository.get(
            job_id
        )

        assert completed_job.status == "completed"
        assert (
            completed_job.output_path
            == "outputs/repository_test.mp4"
        )

        print("Job marked completed.")

        # ---------------------------------
        # DELETE
        # ---------------------------------

        deleted = repository.delete(
            job_id
        )

        assert deleted is True

        assert repository.get(
            job_id
        ) is None

        print("Test job deleted.")

        print()
        print("==============================")
        print("REPOSITORY TEST SUCCESSFUL")
        print("==============================")

    finally:

        db.close()


if __name__ == "__main__":
    main()