"""add user ownership to video jobs"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "d6a56fea1445"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


LEGACY_USER_EMAIL = "registration-test@example.com"


def upgrade() -> None:
    """
    Add user ownership to existing video jobs.
    """

    # ---------------------------------------------
    # 1. Add user_id as nullable temporarily
    # ---------------------------------------------

    with op.batch_alter_table(
        "video_jobs",
        schema=None,
    ) as batch_op:
        batch_op.add_column(
            sa.Column(
                "user_id",
                sa.String(length=100),
                nullable=True,
            )
        )

    # ---------------------------------------------
    # 2. Find the legacy development user
    # ---------------------------------------------

    connection = op.get_bind()

    user_id = connection.execute(
        sa.text(
            """
            SELECT id
            FROM users
            WHERE email = :email
            """
        ),
        {
            "email": LEGACY_USER_EMAIL,
        },
    ).scalar_one_or_none()

    if user_id is None:
        raise RuntimeError(
            "Legacy development user not found: "
            f"{LEGACY_USER_EMAIL}"
        )

    # ---------------------------------------------
    # 3. Assign existing video jobs
    # ---------------------------------------------

    connection.execute(
        sa.text(
            """
            UPDATE video_jobs
            SET user_id = :user_id
            WHERE user_id IS NULL
            """
        ),
        {
            "user_id": user_id,
        },
    )

    # ---------------------------------------------
    # 4. Make user_id required
    # ---------------------------------------------

    with op.batch_alter_table(
        "video_jobs",
        schema=None,
    ) as batch_op:
        batch_op.alter_column(
            "user_id",
            existing_type=sa.String(length=100),
            nullable=False,
        )

        # -----------------------------------------
        # 5. Add ownership index
        # -----------------------------------------

        batch_op.create_index(
            "ix_video_jobs_user_id",
            ["user_id"],
            unique=False,
        )


def downgrade() -> None:
    """
    Remove user ownership from video jobs.
    """

    with op.batch_alter_table(
        "video_jobs",
        schema=None,
    ) as batch_op:
        batch_op.drop_index(
            "ix_video_jobs_user_id"
        )

        batch_op.drop_column(
            "user_id"
        )