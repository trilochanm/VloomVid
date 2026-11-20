"""Add video generation settings and pricing metadata."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c7248c02a221"
down_revision: Union[str, Sequence[str], None] = "8c51b4d097e2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "video_jobs",
        sa.Column("generation_settings", sa.JSON(), nullable=False, server_default="{}"),
    )
    op.add_column(
        "video_jobs",
        sa.Column("estimated_cost_usd_micros", sa.Integer(), nullable=True),
    )
    op.add_column(
        "video_jobs",
        sa.Column("actual_cost_usd_micros", sa.Integer(), nullable=True),
    )
    op.add_column(
        "video_jobs",
        sa.Column("cost_status", sa.String(length=30), nullable=False, server_default="unavailable"),
    )
    op.add_column(
        "video_jobs",
        sa.Column("provider_request_id", sa.String(length=200), nullable=True),
    )
    op.add_column(
        "video_jobs",
        sa.Column("provider_usage_quantity", sa.Numeric(precision=24, scale=6), nullable=True),
    )
    op.add_column(
        "video_jobs",
        sa.Column("provider_usage_unit", sa.String(length=50), nullable=True),
    )
    op.add_column(
        "video_jobs",
        sa.Column("latency_ms", sa.Integer(), nullable=True),
    )

    op.add_column(
        "model_pricing",
        sa.Column("generation_mode", sa.String(length=50), nullable=True),
    )
    op.add_column(
        "model_pricing",
        sa.Column("currency", sa.String(length=3), nullable=False, server_default="USD"),
    )
    op.add_column(
        "model_pricing",
        sa.Column("effective_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "model_pricing",
        sa.Column("source", sa.String(length=500), nullable=False, server_default="Existing configured pricing"),
    )
    op.add_column(
        "model_pricing",
        sa.Column("pricing_parameters", sa.JSON(), nullable=False, server_default="{}"),
    )
    op.execute(
        """
        UPDATE model_pricing
        SET generation_mode = CASE
            WHEN input_type = 'image' THEN 'image-to-video'
            ELSE 'text-to-video'
        END,
        effective_at = CURRENT_TIMESTAMP
        """
    )
    with op.batch_alter_table("model_pricing") as batch_op:
        batch_op.alter_column(
            "generation_mode",
            existing_type=sa.String(length=50),
            nullable=False,
        )
        batch_op.alter_column(
            "effective_at",
            existing_type=sa.DateTime(timezone=True),
            nullable=False,
        )


def downgrade() -> None:
    op.drop_column("model_pricing", "pricing_parameters")
    op.drop_column("model_pricing", "source")
    op.drop_column("model_pricing", "effective_at")
    op.drop_column("model_pricing", "currency")
    op.drop_column("model_pricing", "generation_mode")
    op.drop_column("video_jobs", "latency_ms")
    op.drop_column("video_jobs", "provider_usage_unit")
    op.drop_column("video_jobs", "provider_usage_quantity")
    op.drop_column("video_jobs", "provider_request_id")
    op.drop_column("video_jobs", "cost_status")
    op.drop_column("video_jobs", "actual_cost_usd_micros")
    op.drop_column("video_jobs", "estimated_cost_usd_micros")
    op.drop_column("video_jobs", "generation_settings")
