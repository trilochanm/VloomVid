from fastapi.testclient import TestClient

from backend.api.app import app
from backend.database.connection import SessionLocal
from backend.database.models import (
    CreditLedgerEntryDB,
    UserCreditAccountDB,
    VideoJobDB,
)
from backend.database.user_repository import UserRepository
from backend.services.credit_service import CreditService


client = TestClient(app)


EMAIL = "video-insufficient-credit@example.com"
PASSWORD = "TestPassword123!"


def main():

    print()
    print("==============================")
    print("VIDEO INSUFFICIENT CREDIT TEST")
    print("==============================")

    test_user_id = None

    # ---------------------------------
    # REGISTER USER
    # ---------------------------------

    registration = client.post(
        "/api/v1/auth/register",
        json={
            "email": EMAIL,
            "password": PASSWORD,
        },
    )

    assert registration.status_code in (201, 409)

    print("Test user available.")

    # ---------------------------------
    # LOGIN
    # ---------------------------------

    login = client.post(
        "/api/v1/auth/login",
        json={
            "email": EMAIL,
            "password": PASSWORD,
        },
    )

    assert login.status_code == 200

    token = login.json()["access_token"]

    print("JWT obtained.")

    # ---------------------------------
    # PREPARE INSUFFICIENT CREDITS
    # ---------------------------------

    db = SessionLocal()

    try:

        user = UserRepository(db).get_by_email(EMAIL)

        assert user is not None

        test_user_id = user.id

        db.query(CreditLedgerEntryDB).filter(
            CreditLedgerEntryDB.user_id == user.id
        ).delete(
            synchronize_session=False
        )

        db.query(UserCreditAccountDB).filter(
            UserCreditAccountDB.user_id == user.id
        ).delete(
            synchronize_session=False
        )

        db.query(VideoJobDB).filter(
            VideoJobDB.user_id == user.id
        ).delete(
            synchronize_session=False
        )

        db.commit()

        credit_service = CreditService(db)

        credit_service.grant_credits(
            user_id=user.id,
            amount_microcredits=1000,
            entry_type="subscription",
            reference_id="insufficient_credit_test",
            description="Insufficient credit API test",
        )

        db.commit()

        print(
            "Test credit balance: "
            "1,000 microcredits (10 credits)."
        )

    finally:

        db.close()

    # ---------------------------------
    # REQUEST VIDEO
    # ---------------------------------

    response = client.post(
        "/api/v1/videos",
        json={
            "prompt": "Insufficient credit test video",
            "provider": "fal",
            "model": "fal-ai/wan-25-preview/text-to-video",
            "duration_seconds": 5,
            "resolution": "480p",
            "aspect_ratio": "16:9",
        },
        headers={
            "Authorization": f"Bearer {token}"
        },
    )

    print(
        f"Video request status: "
        f"{response.status_code}"
    )

    print(
        "Video request response:",
        response.json(),
    )

    # At 480p, 5-second WAN costs $0.25 provider cost
    # and $0.50 customer value = 50 credits.
    assert response.status_code == 400

    print(
        "Insufficient credits rejected. OK"
    )

    # ---------------------------------
    # VERIFY NO VIDEO JOB
    # ---------------------------------

    db = SessionLocal()

    try:

        repository_jobs = (
            db.query(VideoJobDB)
            .filter(
                VideoJobDB.user_id == test_user_id
            )
            .all()
        )

        assert len(repository_jobs) == 0

        print(
            "No video job persisted. OK"
        )

        # ---------------------------------
        # VERIFY BALANCE UNCHANGED
        # ---------------------------------

        balance = CreditService(db).get_balance(
            test_user_id
        )

        assert balance == 1000

        print(
            "Credit balance preserved: "
            "1,000 microcredits. OK"
        )

    finally:

        db.close()

    # ---------------------------------
    # VERIFY NO GENERATION CHARGE
    # ---------------------------------

    db = SessionLocal()

    try:

        generation_entries = db.query(
            CreditLedgerEntryDB
        ).filter(
            CreditLedgerEntryDB.user_id == test_user_id,
            CreditLedgerEntryDB.entry_type == "generation",
        ).all()

        assert len(generation_entries) == 0

        print(
            "No generation credit ledger entry. OK"
        )

    finally:

        db.close()

    # ---------------------------------
    # CLEANUP
    # ---------------------------------

    db = SessionLocal()

    try:

        db.query(CreditLedgerEntryDB).filter(
            CreditLedgerEntryDB.user_id == test_user_id
        ).delete(
            synchronize_session=False
        )

        db.query(UserCreditAccountDB).filter(
            UserCreditAccountDB.user_id == test_user_id
        ).delete(
            synchronize_session=False
        )

        db.query(VideoJobDB).filter(
            VideoJobDB.user_id == test_user_id
        ).delete(
            synchronize_session=False
        )

        db.commit()

    finally:

        db.close()

    print()
    print("==============================")
    print(
        "VIDEO INSUFFICIENT CREDIT TEST SUCCESSFUL"
    )
    print("==============================")


if __name__ == "__main__":
    main()