"""create user subscriptions"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "785f0353a08a"
down_revision: Union[str, Sequence[str], None] = "f3de164351d3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create user subscriptions table."""

    op.create_table(
        "user_subscriptions",

        sa.Column(
            "id",
            sa.String(length=100),
            nullable=False,
        ),

        sa.Column(
            "user_id",
            sa.String(length=100),
            nullable=False,
        ),

        sa.Column(
            "plan_id",
            sa.String(length=100),
            nullable=False,
        ),

        sa.Column(
            "status",
            sa.String(length=50),
            nullable=False,
            server_default="active",
        ),

        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),

        sa.Column(
            "current_period_start",
            sa.DateTime(timezone=True),
            nullable=False,
        ),

        sa.Column(
            "current_period_end",
            sa.DateTime(timezone=True),
            nullable=False,
        ),

        sa.Column(
            "cancelled_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),

        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),

        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),

        sa.PrimaryKeyConstraint("id"),
    )

    # ---------------------------------------------------------
    # INDEXES
    # ---------------------------------------------------------

    op.create_index(
        "ix_user_subscriptions_user_id",
        "user_subscriptions",
        ["user_id"],
        unique=False,
    )

    op.create_index(
        "ix_user_subscriptions_plan_id",
        "user_subscriptions",
        ["plan_id"],
        unique=False,
    )

    op.create_index(
        "ix_user_subscriptions_status",
        "user_subscriptions",
        ["status"],
        unique=False,
    )

    op.create_index(
        "ix_user_subscriptions_user_status",
        "user_subscriptions",
        ["user_id", "status"],
        unique=False,
    )


def downgrade() -> None:
    """Remove user subscriptions table."""

    op.drop_index(
        "ix_user_subscriptions_user_status",
        table_name="user_subscriptions",
    )

    op.drop_index(
        "ix_user_subscriptions_status",
        table_name="user_subscriptions",
    )

    op.drop_index(
        "ix_user_subscriptions_plan_id",
        table_name="user_subscriptions",
    )

    op.drop_index(
        "ix_user_subscriptions_user_id",
        table_name="user_subscriptions",
    )

    op.drop_table("user_subscriptions")