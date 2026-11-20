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


USER_A_EMAIL = "video-status-a@example.com"
USER_A_PASSWORD = "TestPassword123!"

USER_B_EMAIL = "video-status-b@example.com"
USER_B_PASSWORD = "TestPassword123!"


client = TestClient(app)



def register_or_login(email: str, password: str) -> str:
    registration = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": password,
        },
    )

    assert registration.status_code in (201, 409)

    login = client.post(
        "/api/v1/auth/login",
        json={
            "email": email,
            "password": password,
        },
    )

    assert login.status_code == 200

    return login.json()["access_token"]


def main():

    print()
    print("==============================")
    print("VIDEO STATUS OWNERSHIP TEST")
    print("==============================")

    # ---------------------------------
    # USERS
    # ---------------------------------

    token_a = register_or_login(
        USER_A_EMAIL,
        USER_A_PASSWORD,
    )

    token_b = register_or_login(
        USER_B_EMAIL,
        USER_B_PASSWORD,
    )

    print("Test users available.")

        # ---------------------------------
    # PREPARE USER A CREDITS
    # ---------------------------------

    db = SessionLocal()

    try:
        user_a = UserRepository(db).get_by_email(
            USER_A_EMAIL
        )

        assert user_a is not None

        # Reset this test user's previous credit data.
        db.query(CreditLedgerEntryDB).filter(
            CreditLedgerEntryDB.user_id == user_a.id
        ).delete(
            synchronize_session=False
        )

        db.query(UserCreditAccountDB).filter(
            UserCreditAccountDB.user_id == user_a.id
        ).delete(
            synchronize_session=False
        )

        db.commit()

        credit_service = CreditService(db)

        credit_service.grant_credits(
            user_id=user_a.id,
            amount_microcredits=10000,
            entry_type="subscription",
            reference_id="video_status_test_subscription",
            description="Video status ownership test credits",
        )

        db.commit()

        print("User A credit balance prepared: 10,000 microcredits.")

    finally:
        db.close()

    # ---------------------------------
    # USER A CREATES JOB
    # ---------------------------------

    response = client.post(
        "/api/v1/videos",
        json={
            "prompt": "Ownership status test video",
            "provider": "fal",
            "model": "fal-ai/wan-25-preview/text-to-video",
            "duration_seconds": 5,
            "resolution": "480p",
            "aspect_ratio": "16:9",
        },
        headers={
            "Authorization": f"Bearer {token_a}"
        },
    )

    assert response.status_code in (200, 201)

    job_id = response.json()["job_id"]
    print(
        f"User A token created job: {job_id}"
    )

    print(
        f"User A created job: {job_id}"
    )

    # ---------------------------------
    # NO AUTHENTICATION
    # ---------------------------------

    response = client.get(
        f"/api/v1/videos/{job_id}"
    )

    assert response.status_code == 401

    print(
        "Unauthenticated status request rejected. "
        "OK"
    )

    # ---------------------------------
    # USER A → OWN JOB
    # ---------------------------------

    response = client.get(
        f"/api/v1/videos/{job_id}",
        headers={
            "Authorization": f"Bearer {token_a}"
        },
    )

    print(
        f"Owner status request: "
        f"{response.status_code}"
    )

    assert response.status_code == 200

    data = response.json()

    assert data["job_id"] == job_id

    print(
        "User A can access User A's job. OK"
    )

    # ---------------------------------
    # USER B → USER A'S JOB
    # ---------------------------------

    response = client.get(
        f"/api/v1/videos/{job_id}",
        headers={
            "Authorization": f"Bearer {token_b}"
        },
    )

    print(
        f"Cross-user status request: "
        f"{response.status_code}"
    )

    assert response.status_code == 404

    print(
        "User B cannot access User A's job. OK"
    )

    # ---------------------------------
    # CLEANUP
    # ---------------------------------

    db = SessionLocal()

    try:
        repository = VideoJobRepository(db)
        repository.delete(job_id)
    finally:
        db.close()

    print()
    print("==============================")
    print("VIDEO STATUS OWNERSHIP TEST SUCCESSFUL")
    print("==============================")


if __name__ == "__main__":
    main()