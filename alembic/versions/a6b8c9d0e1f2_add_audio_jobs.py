"""Add audio_jobs table for standalone AI audio and music generation."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a6b8c9d0e1f2"
down_revision: Union[str, Sequence[str], None] = "f5a9d2e3b1c4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "audio_jobs",
        sa.Column("id", sa.String(length=100), nullable=False),
        sa.Column("user_id", sa.String(length=100), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=True),
        sa.Column("category", sa.String(length=30), nullable=False, server_default="music"),
        sa.Column("prompt", sa.Text(), nullable=False),
        sa.Column("lyrics", sa.Text(), nullable=True),
        sa.Column("provider", sa.String(length=100), nullable=False),
        sa.Column("model", sa.String(length=200), nullable=False),
        sa.Column("status", sa.String(length=50), nullable=False, server_default="queued"),
        sa.Column("duration_seconds", sa.Integer(), nullable=False, server_default="30"),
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
    op.create_index("ix_audio_jobs_user_id", "audio_jobs", ["user_id"])
    op.create_index("ix_audio_jobs_user_created", "audio_jobs", ["user_id", "created_at"])
    op.create_index("ix_audio_jobs_user_idempotency", "audio_jobs", ["user_id", "idempotency_key"])


def downgrade() -> None:
    op.drop_index("ix_audio_jobs_user_idempotency", table_name="audio_jobs")
    op.drop_index("ix_audio_jobs_user_created", table_name="audio_jobs")
    op.drop_index("ix_audio_jobs_user_id", table_name="audio_jobs")
    op.drop_table("audio_jobs")
