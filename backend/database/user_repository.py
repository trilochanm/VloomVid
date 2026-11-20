from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.database.models import UserDB


class UserRepository:
    """
    Handles all database operations for SaaS users.

    Business logic should not directly depend on SQLAlchemy.
    """

    def __init__(self, db: Session):
        self.db = db

    def create(
        self,
        user_id: str,
        email: str,
        password_hash: str | None = None,
        is_active: bool = True,
    ) -> UserDB:
        """
        Create and persist a new user.
        """

        user = UserDB(
            id=user_id,
            email=email,
            password_hash=password_hash,
            is_active=is_active,
        )

        self.db.add(user)
        self.db.flush()
        self.db.refresh(user)

        return user

    def get_by_id(
        self,
        user_id: str,
    ) -> UserDB | None:
        """
        Retrieve a user by ID.
        """

        statement = select(UserDB).where(
            UserDB.id == user_id
        )

        return self.db.scalar(statement)

    def get_by_email(
        self,
        email: str,
    ) -> UserDB | None:
        """
        Retrieve a user by email address.
        """

        statement = select(UserDB).where(
            UserDB.email == email
        )

        return self.db.scalar(statement)

    def update_active_status(
        self,
        user_id: str,
        is_active: bool,
    ) -> UserDB:
        """
        Activate or deactivate a user.
        """

        user = self.get_by_id(user_id)

        if user is None:
            raise ValueError(
                f"User not found: {user_id}"
            )

        user.is_active = is_active

        self.db.commit()
        self.db.refresh(user)

        return user

    def update_password_hash(
        self,
        user_id: str,
        password_hash: str,
    ) -> UserDB:
        """
        Update a user's password hash.
        """
        try:
            user = self.get_by_id(user_id)
            if user is None:
                raise ValueError(f"User not found: {user_id}")
            user.password_hash = password_hash
            user.auth_token_version += 1
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        self.db.refresh(user)
        return user

    def delete(
        self,
        user_id: str,
    ) -> bool:
        """
        Delete a user by ID.
        """

        user = self.get_by_id(user_id)

        if user is None:
            return False

        self.db.delete(user)
        self.db.commit()

        return True