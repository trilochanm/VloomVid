from backend.database.connection import (
    SessionLocal,
    init_db,
)

from backend.database.repository import (
    VideoJobRepository,
)


USER_A = "ce2b7ae6-aa80-4c56-a59f-b84483dd004b"
USER_B = "9334fd73-4695-4478-9e5c-b23e14a8ef6d"


def main():

    print()
    print("==============================")
    print("JOB OWNERSHIP TEST")
    print("==============================")

    init_db()

    db = SessionLocal()

    repository = VideoJobRepository(db)

    job_a = "ownership_test_job_a"
    job_b = "ownership_test_job_b"

    try:

        # ---------------------------------
        # CREATE JOB FOR USER A
        # ---------------------------------

        repository.create(
            job_id=job_a,
            user_id=USER_A,
            prompt="User A video",
            provider="test",
            model="test-model",
        )

        print("Created Job A for User A.")

        # ---------------------------------
        # CREATE JOB FOR USER B
        # ---------------------------------

        repository.create(
            job_id=job_b,
            user_id=USER_B,
            prompt="User B video",
            provider="test",
            model="test-model",
        )

        print("Created Job B for User B.")

        # ---------------------------------
        # USER A → JOB A
        # ---------------------------------

        result = repository.get_for_user(
            job_id=job_a,
            user_id=USER_A,
        )

        assert result is not None
        assert result.user_id == USER_A

        print("User A can access Job A. ✅")

        # ---------------------------------
        # USER B → JOB B
        # ---------------------------------

        result = repository.get_for_user(
            job_id=job_b,
            user_id=USER_B,
        )

        assert result is not None
        assert result.user_id == USER_B

        print("User B can access Job B. ✅")

        # ---------------------------------
        # USER A → JOB B
        # ---------------------------------

        result = repository.get_for_user(
            job_id=job_b,
            user_id=USER_A,
        )

        assert result is None

        print(
            "User A cannot access User B's job. ✅"
        )

        # ---------------------------------
        # USER B → JOB A
        # ---------------------------------

        result = repository.get_for_user(
            job_id=job_a,
            user_id=USER_B,
        )

        assert result is None

        print(
            "User B cannot access User A's job. ✅"
        )

        print()
        print("==============================")
        print("JOB OWNERSHIP TEST SUCCESSFUL")
        print("==============================")

    finally:

        repository.delete(job_a)
        repository.delete(job_b)

        db.close()


if __name__ == "__main__":
    main()