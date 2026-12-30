"""Add avatar_jobs table for talking AI Avatar video generation."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b7c9d0e1f2a3"
down_revision: Union[str, Sequence[str], None] = "a6b8c9d0e1f2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "avatar_jobs",
        sa.Column("id", sa.String(length=100), nullable=False),
        sa.Column("user_id", sa.String(length=100), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=True),
        sa.Column("provider", sa.String(length=100), nullable=False),
        sa.Column("model", sa.String(length=200), nullable=False),
        sa.Column("status", sa.String(length=50), nullable=False, server_default="queued"),
        sa.Column("input_mode", sa.String(length=30), nullable=False, server_default="script"),
        sa.Column("script", sa.Text(), nullable=True),
        sa.Column("resolution", sa.String(length=20), nullable=True),
        sa.Column("duration_seconds", sa.Integer(), nullable=False, server_default="5"),
        sa.Column("image_path", sa.Text(), nullable=False),
        sa.Column("audio_path", sa.Text(), nullable=True),
        sa.Column("output_path", sa.Text(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("generation_settings", sa.JSON(), nullable=False),
        sa.Column("estimated_cost_usd_micros", sa.Integer(), nullable=True),
        sa.Column("actual_cost_usd_micros", sa.Integer(), nullable=True),
        sa.Column("charged_credits_micros", sa.Integer(), nullable=True),
        sa.Column("provider_request_id", sa.String(length=200), nullable=True),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_avatar_jobs_user_id", "avatar_jobs", ["user_id"])
    op.create_index("ix_avatar_jobs_user_created", "avatar_jobs", ["user_id", "created_at"])
    op.create_index("ix_avatar_jobs_user_idempotency", "avatar_jobs", ["user_id", "idempotency_key"])


def downgrade() -> None:
    op.drop_index("ix_avatar_jobs_user_idempotency", table_name="avatar_jobs")
    op.drop_index("ix_avatar_jobs_user_created", table_name="avatar_jobs")
    op.drop_index("ix_avatar_jobs_user_id", table_name="avatar_jobs")
    op.drop_table("avatar_jobs")
