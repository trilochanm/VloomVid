"""create credit accounts and ledger"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "2d8a53944451"
down_revision: Union[str, Sequence[str], None] = "06a218c8d79a"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create credit account and credit ledger tables."""

    # ---------------------------------------------------------
    # USER CREDIT ACCOUNTS
    # ---------------------------------------------------------

    op.create_table(
        "user_credit_accounts",

        sa.Column(
            "user_id",
            sa.String(length=100),
            nullable=False,
        ),

        sa.Column(
            "balance_microcredits",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),

        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),

        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),

        sa.PrimaryKeyConstraint("user_id"),
    )

    # ---------------------------------------------------------
    # CREDIT LEDGER
    # ---------------------------------------------------------

    op.create_table(
        "credit_ledger",

        sa.Column(
            "id",
            sa.String(length=100),
            nullable=False,
        ),

        sa.Column(
            "user_id",
            sa.String(length=100),
            nullable=False,
        ),

        sa.Column(
            "amount_microcredits",
            sa.Integer(),
            nullable=False,
        ),

        sa.Column(
            "entry_type",
            sa.String(length=50),
            nullable=False,
        ),

        sa.Column(
            "reference_id",
            sa.String(length=100),
            nullable=True,
        ),

        sa.Column(
            "description",
            sa.String(length=500),
            nullable=True,
        ),

        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),

        sa.PrimaryKeyConstraint("id"),
    )

    # ---------------------------------------------------------
    # INDEXES
    # ---------------------------------------------------------

    op.create_index(
        "ix_credit_ledger_user_id",
        "credit_ledger",
        ["user_id"],
        unique=False,
    )

    op.create_index(
        "ix_credit_ledger_created_at",
        "credit_ledger",
        ["created_at"],
        unique=False,
    )

    op.create_index(
        "ix_credit_ledger_reference_id",
        "credit_ledger",
        ["reference_id"],
        unique=False,
    )


def downgrade() -> None:
    """Remove credit account and ledger tables."""

    op.drop_index(
        "ix_credit_ledger_reference_id",
        table_name="credit_ledger",
    )

    op.drop_index(
        "ix_credit_ledger_created_at",
        table_name="credit_ledger",
    )

    op.drop_index(
        "ix_credit_ledger_user_id",
        table_name="credit_ledger",
    )

    op.drop_table("credit_ledger")

    op.drop_table("user_credit_accounts")