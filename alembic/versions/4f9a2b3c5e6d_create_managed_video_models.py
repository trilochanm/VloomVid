"""Create managed video models table for administrator provider and model management.

Revision ID: 4f9a2b3c5e6d
Revises: 3e8f1b2c4a5d
Create Date: 2026-10-27
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "4f9a2b3c5e6d"
down_revision: Union[str, Sequence[str], None] = "3e8f1b2c4a5d"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "managed_video_models",
        sa.Column("id", sa.String(length=100), primary_key=True),
        sa.Column("provider_id", sa.String(length=50), nullable=False),
        sa.Column("external_model_id", sa.String(length=255), nullable=False),
        sa.Column("external_image_model_id", sa.String(length=255), nullable=True),
        sa.Column("display_name", sa.String(length=150), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("generation_modes", sa.JSON(), nullable=False),
        sa.Column("input_types", sa.JSON(), nullable=False),
        sa.Column("supported_durations", sa.JSON(), nullable=False),
        sa.Column("supported_resolutions", sa.JSON(), nullable=False),
        sa.Column("supported_aspect_ratios", sa.JSON(), nullable=False),
        sa.Column("supports_audio", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("supports_dialogue", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("supports_reference_images", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("adapter_config", sa.JSON(), nullable=False),
        sa.Column("pricing_type", sa.String(length=50), nullable=False, server_default="per_second"),
        sa.Column("price_unit", sa.String(length=50), nullable=False, server_default="second"),
        sa.Column("billing_quantity", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("base_price_usd_micros", sa.Integer(), nullable=False),
        sa.Column("rates_by_resolution", sa.JSON(), nullable=False),
        sa.Column("rates_by_audio", sa.JSON(), nullable=False),
        sa.Column("promotional_price_usd_micros", sa.Integer(), nullable=True),
        sa.Column("promo_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default=sa.text("1")),
        sa.Column("is_archived", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("validation_status", sa.String(length=50), nullable=False, server_default="unverified"),
        sa.Column("validation_message", sa.Text(), nullable=True),
        sa.Column("last_validated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("replaced_by_model_id", sa.String(length=100), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index(
        "ix_managed_video_models_provider_id",
        "managed_video_models",
        ["provider_id"],
    )
    op.create_index(
        "ix_managed_video_models_external_model_id",
        "managed_video_models",
        ["external_model_id"],
    )
    op.create_index(
        "ix_managed_video_models_status",
        "managed_video_models",
        ["is_enabled", "is_archived"],
    )


def downgrade() -> None:
    op.drop_index("ix_managed_video_models_status", table_name="managed_video_models")
    op.drop_index("ix_managed_video_models_external_model_id", table_name="managed_video_models")
    op.drop_index("ix_managed_video_models_provider_id", table_name="managed_video_models")
    op.drop_table("managed_video_models")
