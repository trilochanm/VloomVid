from fastapi.testclient import TestClient

from backend.api.app import app


client = TestClient(app)


def main():
    print()
    print("==============================")
    print("AUTH LOGIN TEST")
    print("==============================")

    email = "login-test@example.com"
    password = "TestPassword123!"

    # ---------------------------------
    # REGISTER TEST USER
    # ---------------------------------

    registration = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": password,
        },
    )

    assert registration.status_code in (201, 409)

    print("Test user available.")

    # ---------------------------------
    # VALID LOGIN
    # ---------------------------------

    response = client.post(
        "/api/v1/auth/login",
        json={
            "email": email,
            "password": password,
        },
    )

    print(
        f"Login status: {response.status_code}"
    )

    assert response.status_code == 200

    data = response.json()

    assert "access_token" in data
    assert data["access_token"]
    assert data["token_type"] == "bearer"

    print("Login successful.")
    print("Access token returned.")

    # ---------------------------------
    # WRONG PASSWORD
    # ---------------------------------

    wrong_password = client.post(
        "/api/v1/auth/login",
        json={
            "email": email,
            "password": "WrongPassword123!",
        },
    )

    assert wrong_password.status_code == 401

    print("Wrong password rejected.")

    # ---------------------------------
    # UNKNOWN EMAIL
    # ---------------------------------

    wrong_email = client.post(
        "/api/v1/auth/login",
        json={
            "email": "does-not-exist@example.com",
            "password": password,
        },
    )

    assert wrong_email.status_code == 401

    print("Unknown email rejected.")

    print()
    print("==============================")
    print("AUTH LOGIN TEST SUCCESSFUL")
    print("==============================")


if __name__ == "__main__":
    main()