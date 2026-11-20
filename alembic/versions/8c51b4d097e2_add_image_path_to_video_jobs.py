from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "8c51b4d097e2"
down_revision: Union[str, Sequence[str], None] = "04272198d866"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "video_jobs",
        sa.Column("image_path", sa.Text(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("video_jobs", "image_path")
