from datetime import datetime, timedelta
import time
from uuid import uuid4

from sqlalchemy import case, delete, func, select, update
from sqlalchemy.dialects.postgresql import insert as postgresql_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from backend.database.models import (
    PasswordResetRateLimitDB,
    PasswordResetTokenDB,
    UserDB,
)


class PasswordResetRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_user_by_email(self, email: str) -> UserDB | None:
        return self.db.scalar(
            select(UserDB).where(func.lower(UserDB.email) == email.lower())
        )

    def create_token(
        self,
        *,
        user_id: str,
        token_hash: str,
        created_at: datetime,
        expires_at: datetime,
    ) -> PasswordResetTokenDB:
        for attempt in range(5):
            try:
                self.db.execute(
                    update(PasswordResetTokenDB)
                    .where(
                        PasswordResetTokenDB.user_id == user_id,
                        PasswordResetTokenDB.consumed_at.is_(None),
                        PasswordResetTokenDB.revoked_at.is_(None),
                    )
                    .values(revoked_at=created_at)
                    .execution_options(synchronize_session=False)
                )

                token = PasswordResetTokenDB(
                    id=str(uuid4()),
                    user_id=user_id,
                    token_hash=token_hash,
                    created_at=created_at,
                    expires_at=expires_at,
                )
                self.db.add(token)
                self.db.flush()
                return token
            except IntegrityError:
                self.db.rollback()
                if attempt == 4:
                    raise
                time.sleep(0.01 * (2**attempt))

        raise RuntimeError("Unable to create a password-reset token.")

    def consume_token(
        self,
        *,
        token_hash: str,
        now: datetime,
    ) -> tuple[PasswordResetTokenDB, UserDB] | None:
        token = self.db.scalar(
            select(PasswordResetTokenDB).where(
                PasswordResetTokenDB.token_hash == token_hash
            )
        )
        if token is None:
            return None

        token_id = token.id
        user_id = token.user_id
        result = None
        for attempt in range(5):
            try:
                result = self.db.execute(
                    update(PasswordResetTokenDB)
                    .where(
                        PasswordResetTokenDB.id == token_id,
                        PasswordResetTokenDB.token_hash == token_hash,
                        PasswordResetTokenDB.expires_at > now,
                        PasswordResetTokenDB.consumed_at.is_(None),
                        PasswordResetTokenDB.revoked_at.is_(None),
                    )
                    .values(consumed_at=now)
                    .execution_options(synchronize_session=False)
                )
                break
            except OperationalError as error:
                self.db.rollback()
                if (
                    self.db.get_bind().dialect.name != "sqlite"
                    or "locked" not in str(error.orig).lower()
                    or attempt == 4
                ):
                    raise
                time.sleep(0.01 * (2**attempt))

        if result is None:
            return None
        if result.rowcount != 1:
            return None

        user = self.db.get(UserDB, user_id)
        if user is None:
            return None
        return token, user

    def revoke_other_tokens(
        self,
        *,
        user_id: str,
        consumed_token_id: str,
        revoked_at: datetime,
    ) -> None:
        self.db.execute(
            update(PasswordResetTokenDB)
            .where(
                PasswordResetTokenDB.user_id == user_id,
                PasswordResetTokenDB.id != consumed_token_id,
                PasswordResetTokenDB.consumed_at.is_(None),
                PasswordResetTokenDB.revoked_at.is_(None),
            )
            .values(revoked_at=revoked_at)
        )

    def consume_rate_limits(
        self,
        *,
        limits: list[tuple[str, int, int]],
        now: datetime,
    ) -> bool:
        table = PasswordResetRateLimitDB.__table__
        dialect_name = self.db.get_bind().dialect.name
        if dialect_name == "sqlite":
            insert = sqlite_insert
        elif dialect_name == "postgresql":
            insert = postgresql_insert
        else:
            raise RuntimeError(
                f"Password-reset rate limiting is unsupported for {dialect_name}."
            )

        for attempt in range(5):
            allowed = True
            try:
                for key_hash, window_seconds, maximum_attempts in limits:
                    cutoff = now - timedelta(seconds=window_seconds)
                    expired_window = table.c.window_started_at <= cutoff
                    statement = insert(table).values(
                        key_hash=key_hash,
                        window_started_at=now,
                        attempt_count=1,
                    )
                    statement = statement.on_conflict_do_update(
                        index_elements=[table.c.key_hash],
                        set_={
                            "window_started_at": case(
                                (expired_window, now),
                                else_=table.c.window_started_at,
                            ),
                            "attempt_count": case(
                                (expired_window, 1),
                                else_=table.c.attempt_count + 1,
                            ),
                        },
                    ).returning(table.c.attempt_count)
                    attempt_count = self.db.execute(statement).scalar_one()
                    if attempt_count > maximum_attempts:
                        allowed = False

                self.db.execute(
                    delete(PasswordResetRateLimitDB).where(
                        PasswordResetRateLimitDB.window_started_at
                        < now - timedelta(days=7)
                    )
                )
                self.db.commit()
                return allowed
            except OperationalError as error:
                self.db.rollback()
                if (
                    dialect_name != "sqlite"
                    or "locked" not in str(error.orig).lower()
                    or attempt == 4
                ):
                    raise
                time.sleep(0.01 * (2**attempt))
            except Exception:
                self.db.rollback()
                raise

        raise RuntimeError("Unable to apply password-reset rate limits.")
