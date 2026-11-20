"""add interval-specific plan prices"""

from datetime import datetime, timezone
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "b6c1e84a7f20"
down_revision: Union[str, Sequence[str], None] = "a7c92d4e5f10"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


PLAN_PRICES = (
    ("starter", "monthly", 499, 499),
    ("starter", "annual", 4790, 399),
    ("creator", "monthly", 1099, 1099),
    ("creator", "annual", 10550, 879),
    ("pro", "monthly", 1999, 1999),
    ("pro", "annual", 19190, 1599),
)


def upgrade() -> None:
    op.create_table(
        "plan_prices",
        sa.Column("id", sa.String(length=100), nullable=False),
        sa.Column("plan_id", sa.String(length=100), nullable=False),
        sa.Column("billing_interval", sa.String(length=20), nullable=False),
        sa.Column("amount_cents", sa.Integer(), nullable=False),
        sa.Column(
            "currency",
            sa.String(length=3),
            nullable=False,
            server_default="USD",
        ),
        sa.Column(
            "monthly_credit_release",
            sa.Integer(),
            nullable=False,
        ),
        sa.Column(
            "is_active",
            sa.Boolean(),
            nullable=False,
            server_default=sa.true(),
        ),
        sa.Column(
            "version",
            sa.Integer(),
            nullable=False,
            server_default="1",
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "billing_interval IN ('monthly', 'annual')",
            name="ck_plan_prices_billing_interval",
        ),
        sa.CheckConstraint(
            "amount_cents > 0",
            name="ck_plan_prices_positive_amount",
        ),
        sa.CheckConstraint(
            "monthly_credit_release >= 0",
            name="ck_plan_prices_nonnegative_credit_release",
        ),
        sa.CheckConstraint(
            "length(currency) = 3",
            name="ck_plan_prices_currency_length",
        ),
        sa.CheckConstraint(
            "version > 0",
            name="ck_plan_prices_positive_version",
        ),
        sa.ForeignKeyConstraint(
            ["plan_id"],
            ["plans.id"],
            name="fk_plan_prices_plan_id_plans",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "plan_id",
            "billing_interval",
            "version",
            name="uq_plan_prices_plan_interval_version",
        ),
    )
    op.create_index(
        "uq_plan_prices_active_interval",
        "plan_prices",
        ["plan_id", "billing_interval"],
        unique=True,
        sqlite_where=sa.text("is_active = 1"),
        postgresql_where=sa.text("is_active = true"),
    )
    op.create_index(
        "ix_plan_prices_plan_id",
        "plan_prices",
        ["plan_id"],
        unique=False,
    )

    connection = op.get_bind()
    plans = sa.table("plans", sa.column("id", sa.String(length=100)))
    price_rows = sa.table(
        "plan_prices",
        sa.column("id", sa.String(length=100)),
        sa.column("plan_id", sa.String(length=100)),
        sa.column("billing_interval", sa.String(length=20)),
        sa.column("amount_cents", sa.Integer()),
        sa.column("currency", sa.String(length=3)),
        sa.column("monthly_credit_release", sa.Integer()),
        sa.column("is_active", sa.Boolean()),
        sa.column("version", sa.Integer()),
        sa.column("created_at", sa.DateTime(timezone=True)),
        sa.column("updated_at", sa.DateTime(timezone=True)),
    )
    now = datetime.now(timezone.utc)

    for plan_id, interval, amount_cents, monthly_credit_release in PLAN_PRICES:
        plan_exists = connection.execute(
            sa.select(plans.c.id).where(plans.c.id == plan_id)
        ).scalar_one_or_none()
        if plan_exists is None:
            continue

        connection.execute(
            price_rows.insert().values(
                id=f"{plan_id}:{interval}:v1",
                plan_id=plan_id,
                billing_interval=interval,
                amount_cents=amount_cents,
                currency="USD",
                monthly_credit_release=monthly_credit_release,
                is_active=True,
                version=1,
                created_at=now,
                updated_at=now,
            )
        )


def downgrade() -> None:
    op.drop_index(
        "ix_plan_prices_plan_id",
        table_name="plan_prices",
    )
    op.drop_index(
        "uq_plan_prices_active_interval",
        table_name="plan_prices",
    )
    op.drop_table("plan_prices")
