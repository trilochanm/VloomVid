"""Create user OAuth accounts table and make password_hash nullable."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e819b5d1a49f"
down_revision: Union[str, Sequence[str], None] = "c7248c02a221"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Allow nullable password_hash on users table for OAuth-only users
    with op.batch_alter_table("users") as batch_op:
        batch_op.alter_column(
            "password_hash",
            existing_type=sa.String(length=255),
            nullable=True,
        )

    # 2. Create user_oauth_accounts table
    op.create_table(
        "user_oauth_accounts",
        sa.Column("id", sa.String(length=100), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            sa.String(length=100),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("provider", sa.String(length=50), nullable=False),
        sa.Column("provider_user_id", sa.String(length=255), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "provider",
            "provider_user_id",
            name="uq_user_oauth_provider_user_id",
        ),
    )

    op.create_index(
        "ix_user_oauth_accounts_user_id",
        "user_oauth_accounts",
        ["user_id"],
    )
    op.create_index(
        "ix_user_oauth_accounts_provider",
        "user_oauth_accounts",
        ["provider"],
    )


def downgrade() -> None:
    op.drop_index("ix_user_oauth_accounts_provider", table_name="user_oauth_accounts")
    op.drop_index("ix_user_oauth_accounts_user_id", table_name="user_oauth_accounts")
    op.drop_table("user_oauth_accounts")

    with op.batch_alter_table("users") as batch_op:
        batch_op.alter_column(
            "password_hash",
            existing_type=sa.String(length=255),
            nullable=False,
        )
