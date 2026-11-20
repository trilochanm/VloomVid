from fastapi.testclient import TestClient
from backend.api.app import app
from backend.database.connection import SessionLocal
from backend.database.models import (
    CreditLedgerEntryDB,
    UserCreditAccountDB,
)
from backend.database.repository import VideoJobRepository
from backend.database.user_repository import UserRepository
from backend.services.credit_service import CreditService





client = TestClient(app)


EMAIL = "video-auth-test@example.com"
PASSWORD = "TestPassword123!"


def main():

    print()
    print("==============================")
    print("VIDEO API AUTH TEST")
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
    # PREPARE TEST CREDITS
    # ---------------------------------

    db = SessionLocal()

    try:

        user = UserRepository(db).get_by_email(EMAIL)

        assert user is not None
        test_user_id = user.id

        # Clean previous test credit data so repeated test runs
        # always start from the same balance.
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

        db.commit()

        credit_service = CreditService(db)

        credit_service.grant_credits(
            user_id=user.id,
            amount_microcredits=10000,
            entry_type="subscription",
            reference_id="video_auth_test_credits",
            description="Video API auth test credits",
        )

        db.commit()

        print(
            "Test credit account prepared: "
            "10,000 microcredits."
        )

    finally:

        db.close()

    # ---------------------------------
    # NO AUTHENTICATION
    # ---------------------------------

    unauthenticated = client.post(
        "/api/v1/videos",
        json={
            "prompt": "Authentication test video",
        },
    )

    print(
        f"Unauthenticated status: "
        f"{unauthenticated.status_code}"
    )

    assert unauthenticated.status_code == 401

    print("Unauthenticated request rejected.")

    # ---------------------------------
    # AUTHENTICATED REQUEST
    # ---------------------------------

    authenticated = client.post(
        "/api/v1/videos",
        json={
            "prompt": "Authentication test video",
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
        f"Authenticated status: "
        f"{authenticated.status_code}"
    )

    print("Authenticated response:", authenticated.json())

    assert authenticated.status_code in (200, 201)

    data = authenticated.json()

    assert "job_id" in data
    assert "status" in data
    assert "provider" in data
    assert "model" in data
    assert "customer_value_usd" in data
    assert "charged_credits" in data

    assert data["status"] == "queued"
    assert data["provider"] == "fal"
    assert data["model"] == "fal-ai/wan-25-preview/text-to-video"
    assert data["customer_value_usd"] == "0.500000"
    assert data["charged_credits"] == 50

    job_id = data["job_id"]

    
    print(
        f"Video job created: {job_id}"
    )

    # ---------------------------------
    # VERIFY DATABASE OWNERSHIP
    # ---------------------------------

    db = SessionLocal()

    try:

        repository = VideoJobRepository(db)

        job = repository.get(job_id)

        assert job is not None

        print(
            f"Job owner: {job.user_id}"
        )

        # Get authenticated user's ID from the database.
        user = UserRepository(db).get_by_email(EMAIL)

        assert user is not None

        user_id = user.id

        assert job.user_id == user_id

        print(
            "Authenticated user owns the job."
        )

                # ---------------------------------
        # VERIFY BILLING
        # ---------------------------------

        balance = CreditService(db).get_balance(
            user_id
        )

        assert balance == 5000

        print(
            "Remaining balance: "
            "5,000 microcredits. OK"
        )

        generation_entries = db.query(
            CreditLedgerEntryDB
        ).filter(
            CreditLedgerEntryDB.user_id == user_id,
            CreditLedgerEntryDB.entry_type == "generation",
            CreditLedgerEntryDB.reference_id == job_id,
        ).all()

        assert len(generation_entries) == 1

        generation_entry = generation_entries[0]

        assert generation_entry.amount_microcredits == -5000

        print(
            "Generation ledger entry verified. OK"
        )

        assert generation_entry.reference_id == job_id

        print(
            "Ledger references video job. OK"
        )

    finally:

        repository.delete(job_id)

        if test_user_id is not None:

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

        db.commit()
        db.close()

    print()
    print("==============================")
    print("VIDEO API AUTH TEST SUCCESSFUL")
    print("==============================")


if __name__ == "__main__":
    main()