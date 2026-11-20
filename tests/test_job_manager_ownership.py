from backend.database.connection import (
    SessionLocal,
    init_db,
)

from backend.services.job_manager import (
    JobManager,
)


TEST_USER_ID = "ce2b7ae6-aa80-4c56-a59f-b84483dd004b"


def main():

    print()
    print("==============================")
    print("JOB MANAGER OWNERSHIP TEST")
    print("==============================")

    init_db()

    db = SessionLocal()

    manager = JobManager(db)

    try:

        # ---------------------------------
        # CREATE USER-OWNED JOB
        # ---------------------------------

        job = manager.create_job(
            user_id=TEST_USER_ID,
            prompt="Ownership test video",
            provider="huggingface",
            model="Wan-AI/Wan2.2-TI2V-5B",
            duration_seconds=10,
        )

        print(
            f"Created job: {job.id}"
        )

        # ---------------------------------
        # VERIFY OWNERSHIP
        # ---------------------------------

        assert job.user_id == TEST_USER_ID

        print(
            f"Job owner: {job.user_id}"
        )

        # ---------------------------------
        # VERIFY STATUS
        # ---------------------------------

        assert job.status == "queued"

        print(
            "Job status: queued"
        )

        print()
        print("==============================")
        print("JOB MANAGER OWNERSHIP TEST SUCCESSFUL")
        print("==============================")

    finally:

        # Clean up test job directly
        manager.repository.delete(job.id)

        db.close()


if __name__ == "__main__":
    main()