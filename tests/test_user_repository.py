from backend.database.connection import (
    SessionLocal,
    init_db,
)

from backend.database.user_repository import (
    UserRepository,
)


def main():
    print()
    print("==============================")
    print("USER REPOSITORY TEST")
    print("==============================")

    init_db()

    db = SessionLocal()
    repository = UserRepository(db)

    user_id = "user_repository_test_001"
    email = "test-user@example.com"

    try:
        # ---------------------------------
        # CREATE
        # ---------------------------------

        user = repository.create(
            user_id=user_id,
            email=email,
            password_hash="test-password-hash",
        )

        print(f"Created user: {user.id}")

        assert user.id == user_id
        assert user.email == email
        assert user.password_hash == "test-password-hash"
        assert user.is_active is True

        # ---------------------------------
        # GET BY ID
        # ---------------------------------

        retrieved = repository.get_by_id(
            user_id
        )

        assert retrieved is not None
        assert retrieved.id == user_id

        print(
            f"Retrieved user by ID: {retrieved.id}"
        )

        # ---------------------------------
        # GET BY EMAIL
        # ---------------------------------

        retrieved_by_email = repository.get_by_email(
            email
        )

        assert retrieved_by_email is not None
        assert retrieved_by_email.id == user_id

        print(
            f"Retrieved user by email: "
            f"{retrieved_by_email.email}"
        )

        # ---------------------------------
        # DEACTIVATE
        # ---------------------------------

        repository.update_active_status(
            user_id,
            False,
        )

        inactive_user = repository.get_by_id(
            user_id
        )

        assert inactive_user is not None
        assert inactive_user.is_active is False

        print("User deactivated.")

        # ---------------------------------
        # DELETE
        # ---------------------------------

        deleted = repository.delete(
            user_id
        )

        assert deleted is True

        assert (
            repository.get_by_id(user_id)
            is None
        )

        print("Test user deleted.")

        print()
        print("==============================")
        print("USER REPOSITORY TEST SUCCESSFUL")
        print("==============================")

    finally:
        db.close()


if __name__ == "__main__":
    main()