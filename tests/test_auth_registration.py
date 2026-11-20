from fastapi.testclient import TestClient

from backend.api.app import app


client = TestClient(app)


def main():
    print()
    print("==============================")
    print("AUTH REGISTRATION TEST")
    print("==============================")

    email = "registration-test@example.com"
    password = "TestPassword123!"

    # ---------------------------------
    # REGISTER
    # ---------------------------------

    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": password,
        },
    )

    print(
        f"Registration status: {response.status_code}"
    )

    assert response.status_code == 201

    data = response.json()

    assert data["email"] == email
    assert data["is_active"] is True

    # Password must never appear in response
    assert "password" not in data
    assert "password_hash" not in data

    print("User registration successful.")
    print("Password not exposed in response.")

    # ---------------------------------
    # DUPLICATE EMAIL
    # ---------------------------------

    duplicate_response = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": password,
        },
    )

    print(
        "Duplicate registration status: "
        f"{duplicate_response.status_code}"
    )

    assert duplicate_response.status_code == 409

    print("Duplicate email correctly rejected.")

    print()
    print("==============================")
    print("AUTH REGISTRATION TEST SUCCESSFUL")
    print("==============================")


if __name__ == "__main__":
    main()