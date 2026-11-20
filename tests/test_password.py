from backend.auth.password import (
    hash_password,
    verify_password,
)


def main():
    print()
    print("==============================")
    print("PASSWORD SECURITY TEST")
    print("==============================")

    password = "TestPassword123!"

    # ---------------------------------
    # HASH
    # ---------------------------------

    password_hash = hash_password(password)

    assert password_hash
    assert password_hash != password

    print("Password hashed successfully.")

    # ---------------------------------
    # CORRECT PASSWORD
    # ---------------------------------

    assert verify_password(
        password,
        password_hash,
    ) is True

    print("Correct password verified.")

    # ---------------------------------
    # WRONG PASSWORD
    # ---------------------------------

    assert verify_password(
        "WrongPassword123!",
        password_hash,
    ) is False

    print("Wrong password rejected.")

    # ---------------------------------
    # EMPTY PASSWORD
    # ---------------------------------

    try:
        hash_password("")
        raise AssertionError(
            "Empty password should fail."
        )
    except ValueError:
        pass

    print("Empty password rejected.")

    print()
    print("==============================")
    print("PASSWORD SECURITY TEST SUCCESSFUL")
    print("==============================")


if __name__ == "__main__":
    main()