"""Add payment_orders and payment_webhook_events tables for Razorpay billing."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e4f8c1d2a9b0"
down_revision: Union[str, Sequence[str], None] = "c42b7a9d1e6f"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "payment_orders",
        sa.Column("id", sa.String(length=100), nullable=False),
        sa.Column("user_id", sa.String(length=100), nullable=False),
        sa.Column("plan_id", sa.String(length=100), nullable=False),
        sa.Column("plan_price_id", sa.String(length=100), nullable=False),
        sa.Column("billing_interval", sa.String(length=20), nullable=False),
        sa.Column(
            "provider",
            sa.String(length=30),
            nullable=False,
            server_default="razorpay",
        ),
        sa.Column("provider_order_id", sa.String(length=120), nullable=False),
        sa.Column("provider_payment_id", sa.String(length=120), nullable=True),
        sa.Column("provider_signature", sa.String(length=256), nullable=True),
        sa.Column("amount_cents", sa.Integer(), nullable=False),
        sa.Column(
            "currency",
            sa.String(length=3),
            nullable=False,
            server_default="USD",
        ),
        sa.Column(
            "status",
            sa.String(length=30),
            nullable=False,
            server_default="created",
        ),
        sa.Column("subscription_id", sa.String(length=100), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "billing_interval IN ('monthly', 'annual')",
            name="ck_payment_orders_billing_interval",
        ),
        sa.CheckConstraint(
            "amount_cents > 0",
            name="ck_payment_orders_positive_amount",
        ),
        sa.CheckConstraint(
            "status IN ('created', 'paid', 'failed', 'refunded')",
            name="ck_payment_orders_status",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_payment_orders_user_id_users",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["plan_id"],
            ["plans.id"],
            name="fk_payment_orders_plan_id_plans",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["plan_price_id"],
            ["plan_prices.id"],
            name="fk_payment_orders_plan_price_id_plan_prices",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "provider_order_id",
            name="uq_payment_orders_provider_order_id",
        ),
        sa.UniqueConstraint(
            "provider_payment_id",
            name="uq_payment_orders_provider_payment_id",
        ),
    )
    op.create_index(
        "ix_payment_orders_user_id",
        "payment_orders",
        ["user_id"],
        unique=False,
    )
    op.create_index(
        "ix_payment_orders_plan_id",
        "payment_orders",
        ["plan_id"],
        unique=False,
    )
    op.create_index(
        "ix_payment_orders_provider_order_id",
        "payment_orders",
        ["provider_order_id"],
        unique=True,
    )
    op.create_index(
        "ix_payment_orders_status",
        "payment_orders",
        ["status"],
        unique=False,
    )

    op.create_table(
        "payment_webhook_events",
        sa.Column("id", sa.String(length=100), nullable=False),
        sa.Column(
            "provider",
            sa.String(length=30),
            nullable=False,
            server_default="razorpay",
        ),
        sa.Column("event_id", sa.String(length=150), nullable=False),
        sa.Column("event_type", sa.String(length=100), nullable=False),
        sa.Column("provider_order_id", sa.String(length=120), nullable=True),
        sa.Column("provider_payment_id", sa.String(length=120), nullable=True),
        sa.Column(
            "status",
            sa.String(length=30),
            nullable=False,
            server_default="processed",
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "event_id",
            name="uq_payment_webhook_events_event_id",
        ),
    )
    op.create_index(
        "ix_payment_webhook_events_event_id",
        "payment_webhook_events",
        ["event_id"],
        unique=True,
    )
    op.create_index(
        "ix_payment_webhook_events_provider_order_id",
        "payment_webhook_events",
        ["provider_order_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_payment_webhook_events_provider_order_id",
        table_name="payment_webhook_events",
    )
    op.drop_index(
        "ix_payment_webhook_events_event_id",
        table_name="payment_webhook_events",
    )
    op.drop_table("payment_webhook_events")

    op.drop_index("ix_payment_orders_status", table_name="payment_orders")
    op.drop_index("ix_payment_orders_provider_order_id", table_name="payment_orders")
    op.drop_index("ix_payment_orders_plan_id", table_name="payment_orders")
    op.drop_index("ix_payment_orders_user_id", table_name="payment_orders")
    op.drop_table("payment_orders")
