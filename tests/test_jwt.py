from backend.auth.jwt import (
    create_access_token,
    decode_access_token,
)


def main():
    print()
    print("==============================")
    print("JWT SECURITY TEST")
    print("==============================")

    user_id = "jwt_test_user_001"

    # ---------------------------------
    # CREATE TOKEN
    # ---------------------------------

    token = create_access_token(user_id)

    assert token
    assert isinstance(token, str)

    print("Access token created.")

    # ---------------------------------
    # DECODE TOKEN
    # ---------------------------------

    payload = decode_access_token(token)

    assert payload["sub"] == user_id
    assert "iat" in payload
    assert "exp" in payload

    print("Access token decoded successfully.")
    print(f"Token subject: {payload['sub']}")

    print()
    print("==============================")
    print("JWT SECURITY TEST SUCCESSFUL")
    print("==============================")


if __name__ == "__main__":
    main()