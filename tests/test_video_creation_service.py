from decimal import Decimal

from backend.database.connection import SessionLocal
from backend.database.models import (
    CreditLedgerEntryDB,
    UserCreditAccountDB,
    VideoJobDB,
)
from backend.services.credit_service import CreditService
from backend.services.video_creation_service import VideoCreationService


TEST_USER_ID = "video_creation_service_test_user"

PROVIDER = "fal"
MODEL = "fal-ai/wan-25-preview/text-to-video"
DURATION_SECONDS = 5


def cleanup(db):
    db.query(CreditLedgerEntryDB).filter(
        CreditLedgerEntryDB.user_id == TEST_USER_ID
    ).delete(
        synchronize_session=False
    )

    db.query(VideoJobDB).filter(
        VideoJobDB.user_id == TEST_USER_ID
    ).delete(
        synchronize_session=False
    )

    db.query(UserCreditAccountDB).filter(
        UserCreditAccountDB.user_id == TEST_USER_ID
    ).delete(
        synchronize_session=False
    )

    db.commit()


def main():

    print()
    print("==============================")
    print("VIDEO CREATION SERVICE TEST")
    print("==============================")

    db = SessionLocal()

    try:
        cleanup(db)

        credit_service = CreditService(db)
        service = VideoCreationService(db)

        # ---------------------------------
        # GRANT TEST CREDITS
        # ---------------------------------

        credit_service.grant_credits(
            user_id=TEST_USER_ID,
            amount_microcredits=10000,
            entry_type="subscription",
            reference_id="video_creation_test_subscription",
            description="Test subscription",
        )

        db.commit()

        print("Test credits granted: 10,000 microcredits.")

        # ---------------------------------
        # CREATE VIDEO JOB
        # ---------------------------------

        job, customer_value, charged_microcredits = (
            service.create_video_job(
                user_id=TEST_USER_ID,
                prompt="Atomic billing test video",
                provider=PROVIDER,
                model=MODEL,
                duration_seconds=DURATION_SECONDS,
                generation_settings={
                    "resolution": "480p",
                    "aspect_ratio": "16:9",
                },
            )
        )

        assert job.id
        assert job.status == "queued"

        assert customer_value == Decimal("0.500000")
        assert charged_microcredits == 5000

        print(f"Job created: {job.id}")
        print("Customer value: $0.50")
        print("Charged: 5,000 microcredits")

        # ---------------------------------
        # VERIFY BALANCE
        # ---------------------------------

        balance = credit_service.get_balance(
            TEST_USER_ID
        )

        assert balance == 5000

        print("Remaining balance: 5,000 microcredits.")

        # ---------------------------------
        # VERIFY LEDGER REFERENCE
        # ---------------------------------

        ledger = credit_service.repository.get_ledger(
            TEST_USER_ID
        )

        generation_entries = [
            entry
            for entry in ledger
            if entry.entry_type == "generation"
        ]

        assert len(generation_entries) == 1
        assert generation_entries[0].amount_microcredits == -5000
        assert generation_entries[0].reference_id == job.id

        print("Credit ledger references video job. OK")

        # ---------------------------------
        # COMMIT SUCCESSFUL TRANSACTION
        # ---------------------------------

        db.commit()

        # ---------------------------------
        # VERIFY PERSISTENCE
        # ---------------------------------

        saved_job = (
            db.query(VideoJobDB)
            .filter(VideoJobDB.id == job.id)
            .first()
        )

        assert saved_job is not None
        assert saved_job.user_id == TEST_USER_ID

        print("Video job persisted successfully. OK")

        print()
        print("==============================")
        print("VIDEO CREATION SERVICE TEST SUCCESSFUL")
        print("==============================")

        
        # ---------------------------------
        # INSUFFICIENT CREDITS / ROLLBACK
        # ---------------------------------

        cleanup(db)

        credit_service.grant_credits(
            user_id=TEST_USER_ID,
            amount_microcredits=1000,
            entry_type="subscription",
            reference_id="rollback_test_subscription",
            description="Rollback test credits",
        )

        db.commit()

        print()
        print("Rollback test: 1,000 microcredits available.")

        try:
            service.create_video_job(
                user_id=TEST_USER_ID,
                prompt="Insufficient credits rollback test",
                provider=PROVIDER,
                model=MODEL,
                duration_seconds=DURATION_SECONDS,
                generation_settings={
                    "resolution": "480p",
                    "aspect_ratio": "16:9",
                },
            )

            raise AssertionError(
                "Video creation should fail with insufficient credits."
            )

        except ValueError as error:
            assert str(error) == "Insufficient credits."
            print("Insufficient credits rejected. OK")

            db.rollback()

        # ---------------------------------
        # VERIFY BALANCE WAS NOT DEDUCTED
        # ---------------------------------

        balance = credit_service.get_balance(
            TEST_USER_ID
        )

        assert balance == 1000

        print(
            "Balance preserved after rollback: "
            "1,000 microcredits. OK"
        )

        # ---------------------------------
        # VERIFY NO JOB WAS PERSISTED
        # ---------------------------------

        jobs = (
            db.query(VideoJobDB)
            .filter(
                VideoJobDB.user_id == TEST_USER_ID,
                VideoJobDB.prompt
                == "Insufficient credits rollback test",
            )
            .all()
        )

        assert len(jobs) == 0

        print("No video job persisted after rollback. OK")

    finally:
        cleanup(db)
        db.close()



        # ---------------------------------
        # VERIFY NO GENERATION LEDGER
        # ---------------------------------

        ledger = credit_service.repository.get_ledger(
            TEST_USER_ID
        )

        generation_entries = [
            entry
            for entry in ledger
            if entry.entry_type == "generation"
        ]

        assert len(generation_entries) == 0

        print(
            "No generation credit ledger entry created. OK"
        )

if __name__ == "__main__":
    main()