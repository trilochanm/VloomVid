from typing import Sequence
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.database.models import UserOAuthAccountDB


class OAuthRepository:
    """
    Handles database operations for linked external OAuth accounts.
    """

    def __init__(self, db: Session):
        self.db = db

    def create(
        self,
        oauth_id: str,
        user_id: str,
        provider: str,
        provider_user_id: str,
        email: str | None = None,
    ) -> UserOAuthAccountDB:
        """
        Create and persist a new linked OAuth account record.
        Uses flush() to keep transaction control with the caller.
        """
        account = UserOAuthAccountDB(
            id=oauth_id,
            user_id=user_id,
            provider=provider.lower().strip(),
            provider_user_id=provider_user_id,
            email=email.lower().strip() if email else None,
        )
        self.db.add(account)
        self.db.flush()
        self.db.refresh(account)
        return account

    def get_by_provider_user_id(
        self,
        provider: str,
        provider_user_id: str,
    ) -> UserOAuthAccountDB | None:
        """
        Retrieve an OAuth account by provider name and provider's unique user ID.
        """
        statement = select(UserOAuthAccountDB).where(
            UserOAuthAccountDB.provider == provider.lower().strip(),
            UserOAuthAccountDB.provider_user_id == str(provider_user_id),
        )
        return self.db.scalar(statement)

    def get_by_user_and_provider(
        self,
        user_id: str,
        provider: str,
    ) -> UserOAuthAccountDB | None:
        """
        Retrieve a specific user's OAuth account for a given provider.
        """
        statement = select(UserOAuthAccountDB).where(
            UserOAuthAccountDB.user_id == user_id,
            UserOAuthAccountDB.provider == provider.lower().strip(),
        )
        return self.db.scalar(statement)

    def list_for_user(
        self,
        user_id: str,
    ) -> Sequence[UserOAuthAccountDB]:
        """
        List all linked OAuth providers for a given user.
        """
        statement = (
            select(UserOAuthAccountDB)
            .where(UserOAuthAccountDB.user_id == user_id)
            .order_by(UserOAuthAccountDB.created_at.asc())
        )
        return self.db.scalars(statement).all()
