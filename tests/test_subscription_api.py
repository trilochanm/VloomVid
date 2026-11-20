from fastapi.testclient import TestClient

from backend.api.app import app


USER_A_EMAIL = "subscription-api-a@example.com"
USER_A_PASSWORD = "TestPassword123!"

USER_B_EMAIL = "subscription-api-b@example.com"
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
    print("SUBSCRIPTION API TEST")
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
    # NO AUTHENTICATION
    # ---------------------------------

    response = client.post(
        "/api/v1/subscriptions",
        params={
            "plan_id": "starter",
        },
    )

    assert response.status_code == 401

    print(
        "Unauthenticated subscription request "
        "rejected. OK"
    )

    # ---------------------------------
    # USER A → CREATE SUBSCRIPTION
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

    assert response.status_code == 200

    data = response.json()

    subscription_id = data["subscription_id"]

    assert data["user_id"] is not None
    assert data["plan_id"] == "starter"
    assert data["status"] == "active"

    print(
        f"User A created subscription: "
        f"{subscription_id}"
    )

    # ---------------------------------
    # USER A → VERIFY OWN SUBSCRIPTION
    # ---------------------------------

    response = client.get(
        "/api/v1/subscriptions/me",
        headers={
            "Authorization": f"Bearer {token_a}"
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["subscription_id"] == subscription_id
    assert data["plan_id"] == "starter"
    assert data["status"] == "active"

    print(
        "User A can retrieve own subscription. OK"
    )

    # ---------------------------------
    # VERIFY CREDITS
    # ---------------------------------

    # Starter plan:
    # 900 credits × 100 microcredits
    #
    # We will verify this through the database
    # after the subscription API flow.

    # ---------------------------------
    # DUPLICATE SUBSCRIPTION
    # ---------------------------------

    response = client.post(
        "/api/v1/subscriptions",
        params={
            "plan_id": "creator",
        },
        headers={
            "Authorization": f"Bearer {token_a}"
        },
    )

    assert response.status_code == 400

    print(
        "Duplicate active subscription rejected. OK"
    )

    # ---------------------------------
    # USER B → USER A SUBSCRIPTION
    # ---------------------------------

    response = client.post(
        f"/api/v1/subscriptions/"
        f"{subscription_id}/cancel",
        headers={
            "Authorization": f"Bearer {token_b}"
        },
    )

    assert response.status_code == 404

    print(
        "User B cannot cancel User A's "
        "subscription. OK"
    )

    # ---------------------------------
    # USER A → CANCEL OWN SUBSCRIPTION
    # ---------------------------------

    response = client.post(
        f"/api/v1/subscriptions/"
        f"{subscription_id}/cancel",
        headers={
            "Authorization": f"Bearer {token_a}"
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["subscription_id"] == subscription_id
    assert data["status"] == "cancelled"

    print(
        "User A cancelled own subscription. OK"
    )

    # ---------------------------------
    # ACTIVE SUBSCRIPTION AFTER CANCEL
    # ---------------------------------

    response = client.get(
        "/api/v1/subscriptions/me",
        headers={
            "Authorization": f"Bearer {token_a}"
        },
    )

    assert response.status_code == 404

    print(
        "Cancelled subscription excluded "
        "from active subscription lookup. OK"
    )

    print()
    print("==============================")
    print(
        "SUBSCRIPTION API TEST SUCCESSFUL"
    )
    print("==============================")


if __name__ == "__main__":
    main()