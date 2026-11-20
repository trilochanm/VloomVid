"""add billing quantity to model pricing"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "06a218c8d79a"
down_revision: Union[str, Sequence[str], None] = "5ea25d977cfb"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add billing quantity to model pricing."""

    op.add_column(
        "model_pricing",
        sa.Column(
            "billing_quantity",
            sa.Integer(),
            nullable=False,
            server_default="1",
        ),
    )


def downgrade() -> None:
    """Remove billing quantity from model pricing."""

    op.drop_column(
        "model_pricing",
        "billing_quantity",
    )