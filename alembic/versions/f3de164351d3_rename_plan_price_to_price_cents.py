"""rename plan price to price cents"""

from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = "f3de164351d3"
down_revision: Union[str, Sequence[str], None] = "2d8a53944451"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Rename plan price column to price_cents."""

    op.alter_column(
        "plans",
        "price",
        new_column_name="price_cents",
    )


def downgrade() -> None:
    """Rename price_cents back to price."""

    op.alter_column(
        "plans",
        "price_cents",
        new_column_name="price",
    )