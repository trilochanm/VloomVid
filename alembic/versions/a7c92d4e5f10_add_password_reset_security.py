"""Add password reset tokens, rate limits, and auth token versioning."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a7c92d4e5f10"
down_revision: Union[str, Sequence[str], None] = "4f9a2b3c5e6d"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("users") as batch_op:
        batch_op.add_column(
            sa.Column(
                "auth_token_version",
                sa.Integer(),
                nullable=False,
                server_default="0",
            )
        )

    op.create_table(
        "password_reset_tokens",
        sa.Column("id", sa.String(length=100), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            sa.String(length=100),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint(
            "token_hash",
            name="uq_password_reset_tokens_token_hash",
        ),
    )
    op.create_index(
        "ix_password_reset_tokens_user_id",
        "password_reset_tokens",
        ["user_id"],
    )
    op.create_index(
        "ix_password_reset_tokens_expires_at",
        "password_reset_tokens",
        ["expires_at"],
    )
    op.create_index(
        "uq_password_reset_tokens_active_user",
        "password_reset_tokens",
        ["user_id"],
        unique=True,
        sqlite_where=sa.text(
            "consumed_at IS NULL AND revoked_at IS NULL"
        ),
        postgresql_where=sa.text(
            "consumed_at IS NULL AND revoked_at IS NULL"
        ),
    )

    op.create_table(
        "password_reset_rate_limits",
        sa.Column("key_hash", sa.String(length=64), primary_key=True, nullable=False),
        sa.Column("window_started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("attempt_count", sa.Integer(), nullable=False),
    )
    op.create_index(
        "ix_password_reset_rate_limits_window_started_at",
        "password_reset_rate_limits",
        ["window_started_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_password_reset_rate_limits_window_started_at",
        table_name="password_reset_rate_limits",
    )
    op.drop_table("password_reset_rate_limits")

    op.drop_index(
        "ix_password_reset_tokens_expires_at",
        table_name="password_reset_tokens",
    )
    op.drop_index(
        "uq_password_reset_tokens_active_user",
        table_name="password_reset_tokens",
    )
    op.drop_index(
        "ix_password_reset_tokens_user_id",
        table_name="password_reset_tokens",
    )
    op.drop_table("password_reset_tokens")

    with op.batch_alter_table("users") as batch_op:
        batch_op.drop_column("auth_token_version")
