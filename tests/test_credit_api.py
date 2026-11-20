from fastapi.testclient import TestClient

from backend.api.app import app
from backend.database.connection import SessionLocal
from backend.database.models import (
    CreditLedgerEntryDB,
    UserCreditAccountDB,
    UserSubscriptionDB,
    UserDB,
)


USER_A_EMAIL = "credit-api-a@example.com"
USER_A_PASSWORD = "TestPassword123!"

USER_B_EMAIL = "credit-api-b@example.com"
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
    print("CREDIT API TEST")
    print("==============================")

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
    # CLEANUP CREDIT/SUBSCRIPTION DATA
    # ---------------------------------

    db = SessionLocal()

    try:
        users = db.query(UserDB).filter(
            UserDB.email.in_([
                USER_A_EMAIL,
                USER_B_EMAIL,
            ])
        ).all()

        user_ids = [user.id for user in users]

        # Delete ledger entries first
        db.query(CreditLedgerEntryDB).filter(
            CreditLedgerEntryDB.user_id.in_(user_ids)
        ).delete(
            synchronize_session=False
        )

        # Delete credit accounts
        db.query(UserCreditAccountDB).filter(
            UserCreditAccountDB.user_id.in_(user_ids)
        ).delete(
            synchronize_session=False
        )

        # Delete subscriptions
        db.query(UserSubscriptionDB).filter(
            UserSubscriptionDB.user_id.in_(user_ids)
        ).delete(
            synchronize_session=False
        )

        db.commit()

    finally:
        db.close()

    # ---------------------------------
    # NO AUTHENTICATION
    # ---------------------------------

    response = client.get(
        "/api/v1/credits/me"
    )

    assert response.status_code == 401

    print(
        "Unauthenticated credit request rejected. OK"
    )

    # ---------------------------------
    # USER A SUBSCRIBES TO STARTER
    # ---------------------------------

    response = client.post(
        "/api/v1/subscriptions",
        params={
            "plan_id": "starter",
        },
        headers={
            "Authorization": f"Bearer {token_a}"
        },
    )

    print("Credit response status:", response.status_code)
    print("Credit response body:", response.text)

    assert response.status_code == 200

    print(
        "User A subscribed to Starter. OK"
    )

    # ---------------------------------
    # USER A → CREDIT BALANCE
    # ---------------------------------

    response = client.get(
        "/api/v1/credits/me",
        headers={
            "Authorization": f"Bearer {token_a}"
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["balance_microcredits"] == 90000
    assert data["balance_credits"] == 900

    print(
        "User A balance: "
        "90,000 microcredits / 900 credits. OK"
    )

    # ---------------------------------
    # USER B → CREDIT BALANCE
    # ---------------------------------

    response = client.get(
        "/api/v1/credits/me",
        headers={
            "Authorization": f"Bearer {token_b}"
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["balance_microcredits"] == 0
    assert data["balance_credits"] == 0

    print(
        "User B cannot access User A's balance. OK"
    )

    print()
    print("==============================")
    print("CREDIT API TEST SUCCESSFUL")
    print("==============================")


if __name__ == "__main__":
    main()