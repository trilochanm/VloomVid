"""Add image_jobs table for standalone AI image generation."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "f5a9d2e3b1c4"
down_revision: Union[str, Sequence[str], None] = "e4f8c1d2a9b0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "image_jobs",
        sa.Column("id", sa.String(length=100), nullable=False),
        sa.Column("user_id", sa.String(length=100), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=True),
        sa.Column("prompt", sa.Text(), nullable=False),
        sa.Column("negative_prompt", sa.Text(), nullable=True),
        sa.Column("provider", sa.String(length=100), nullable=False),
        sa.Column("model", sa.String(length=200), nullable=False),
        sa.Column("status", sa.String(length=50), nullable=False, server_default="queued"),
        sa.Column("aspect_ratio", sa.String(length=20), nullable=False, server_default="1:1"),
        sa.Column("quality_tier", sa.String(length=20), nullable=False, server_default="standard"),
        sa.Column("num_images", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("width", sa.Integer(), nullable=True),
        sa.Column("height", sa.Integer(), nullable=True),
        sa.Column("output_paths", sa.JSON(), nullable=False),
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
    op.create_index("ix_image_jobs_user_id", "image_jobs", ["user_id"])
    op.create_index("ix_image_jobs_user_created", "image_jobs", ["user_id", "created_at"])
    op.create_index("ix_image_jobs_user_idempotency", "image_jobs", ["user_id", "idempotency_key"])


def downgrade() -> None:
    op.drop_index("ix_image_jobs_user_idempotency", table_name="image_jobs")
    op.drop_index("ix_image_jobs_user_created", table_name="image_jobs")
    op.drop_index("ix_image_jobs_user_id", table_name="image_jobs")
    op.drop_table("image_jobs")
