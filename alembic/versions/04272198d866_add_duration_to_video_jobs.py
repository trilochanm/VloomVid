from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "04272198d866"
down_revision: Union[str, Sequence[str], None] = "785f0353a08a"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""

    op.add_column(
        "video_jobs",
        sa.Column(
            "duration_seconds",
            sa.Integer(),
            nullable=False,
            server_default="10",
        ),
    )

    # Remove the temporary database default.
    # New jobs will explicitly provide duration_seconds.
    op.alter_column(
        "video_jobs",
        "duration_seconds",
        server_default=None,
    )


def downgrade() -> None:
    """Downgrade schema."""

    op.drop_column(
        "video_jobs",
        "duration_seconds",
    )