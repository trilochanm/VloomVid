"""create subscription plans"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "3e4c037f9bc4"
down_revision: Union[str, Sequence[str], None] = "d6a56fea1445"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create the plans table."""

    op.create_table(
        "plans",
        sa.Column(
            "id",
            sa.String(length=100),
            nullable=False,
        ),
        sa.Column(
            "name",
            sa.String(length=100),
            nullable=False,
        ),
        sa.Column(
            "monthly_credits",
            sa.Integer(),
            nullable=False,
        ),
        sa.Column(
            "price",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
        sa.Column(
            "is_active",
            sa.Boolean(),
            nullable=False,
            server_default=sa.true(),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )

    op.create_index(
        "ix_plans_name",
        "plans",
        ["name"],
        unique=True,
    )


def downgrade() -> None:
    """Drop the plans table."""

    op.drop_index(
        "ix_plans_name",
        table_name="plans",
    )

    op.drop_table("plans")