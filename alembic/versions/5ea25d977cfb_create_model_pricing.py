"""create model pricing"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "5ea25d977cfb"
down_revision: Union[str, Sequence[str], None] = "3e4c037f9bc4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create model pricing table."""

    op.create_table(
        "model_pricing",

        sa.Column(
            "id",
            sa.String(length=100),
            nullable=False,
        ),

        sa.Column(
            "provider",
            sa.String(length=100),
            nullable=False,
        ),

        sa.Column(
            "model",
            sa.String(length=200),
            nullable=False,
        ),

        sa.Column(
            "input_type",
            sa.String(length=50),
            nullable=False,
        ),

        sa.Column(
            "output_type",
            sa.String(length=50),
            nullable=False,
        ),

        sa.Column(
            "billing_unit",
            sa.String(length=50),
            nullable=False,
        ),

        sa.Column(
            "price_usd_micros",
            sa.Integer(),
            nullable=False,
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
    )

    op.create_index(
        "ix_model_pricing_provider",
        "model_pricing",
        ["provider"],
        unique=False,
    )

    op.create_index(
        "ix_model_pricing_model",
        "model_pricing",
        ["model"],
        unique=False,
    )


def downgrade() -> None:
    """Drop model pricing table."""

    op.drop_index(
        "ix_model_pricing_model",
        table_name="model_pricing",
    )

    op.drop_index(
        "ix_model_pricing_provider",
        table_name="model_pricing",
    )

    op.drop_table("model_pricing")