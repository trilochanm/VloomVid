from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from backend.auth.dependencies import get_current_user
from backend.api.auth_routes import router as auth_router
from backend.database.models import UserDB


app = FastAPI()

app.include_router(auth_router)


@app.get("/test-protected")
def protected(
    current_user: UserDB = Depends(
        get_current_user
    ),
):
    return {
        "user_id": current_user.id,
        "email": current_user.email,
    }


client = TestClient(app)


def main():
    print()
    print("==============================")
    print("AUTH DEPENDENCY TEST")
    print("==============================")

    email = "dependency-test@example.com"
    password = "TestPassword123!"

    # ---------------------------------
    # Register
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
    # Login
    # ---------------------------------

    login = client.post(
        "/api/v1/auth/login",
        json={
            "email": email,
            "password": password,
        },
    )

    assert login.status_code == 200

    token = login.json()["access_token"]

    print("JWT obtained.")

    # ---------------------------------
    # Protected endpoint
    # ---------------------------------

    protected = client.get(
        "/test-protected",
        headers={
            "Authorization": f"Bearer {token}"
        },
    )

    print(
        f"Authenticated request status: "
        f"{protected.status_code}"
    )

    assert protected.status_code == 200

    data = protected.json()

    assert data["email"] == email

    print("Authenticated user resolved.")

    # ---------------------------------
    # No token
    # ---------------------------------

    unauthenticated = client.get(
        "/test-protected"
    )

    assert unauthenticated.status_code == 401

    print("Unauthenticated request rejected.")

    print()
    print("==============================")
    print("AUTH DEPENDENCY TEST SUCCESSFUL")
    print("==============================")


if __name__ == "__main__":
    main()