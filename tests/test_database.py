from backend.database.connection import (
    init_db,
    SessionLocal,
)

from backend.database.models import (
    VideoJobDB,
)


def main():

    print()
    print("==============================")
    print("DATABASE TEST")
    print("==============================")

    # -----------------------------------------
    # Create database tables
    # -----------------------------------------

    init_db()

    print("Database initialized.")

    # -----------------------------------------
    # Open session
    # -----------------------------------------

    db = SessionLocal()

    try:

        print("Database session created.")

        # -------------------------------------
        # Create test record
        # -------------------------------------

        job = VideoJobDB(
            id="db_test_001",
            prompt="A cinematic sunset over Bhubaneswar",
            provider="huggingface",
            model="Wan-AI/Wan2.2-TI2V-5B",
            status="queued",
        )

        db.add(job)

        db.commit()

        print("Test job inserted.")

        # -------------------------------------
        # Read record
        # -------------------------------------

        result = db.get(
            VideoJobDB,
            "db_test_001",
        )

        assert result is not None

        print(
            f"Retrieved job: {result.id}"
        )

        assert (
            result.prompt
            == "A cinematic sunset over Bhubaneswar"
        )

        # -------------------------------------
        # Cleanup test record
        # -------------------------------------

        db.delete(result)

        db.commit()

        print("Test record removed.")

    finally:

        db.close()

    print()
    print("==============================")
    print("DATABASE TEST SUCCESSFUL")
    print("==============================")


if __name__ == "__main__":
    main()