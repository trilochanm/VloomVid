"""Update Free plan introductory credits from 100 to 15."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c8d0e1f2a3b4"
down_revision: Union[str, Sequence[str], None] = "b7c9d0e1f2a3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        sa.text("UPDATE plans SET monthly_credits = 15 WHERE id = 'free' AND monthly_credits = 100")
    )


def downgrade() -> None:
    op.execute(
        sa.text("UPDATE plans SET monthly_credits = 100 WHERE id = 'free' AND monthly_credits = 15")
    )
