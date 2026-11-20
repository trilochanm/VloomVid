import importlib.util
from pathlib import Path

from alembic.migration import MigrationContext
from alembic.operations import Operations
import sqlalchemy as sa


MIGRATION_PATH = (
    Path(__file__).resolve().parents[1]
    / "alembic"
    / "versions"
    / "b6c1e84a7f20_add_interval_specific_plan_prices.py"
)


def _load_migration():
    spec = importlib.util.spec_from_file_location(
        "plan_price_migration",
        MIGRATION_PATH,
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_plan_price_migration_backfills_without_changing_legacy_prices():
    engine = sa.create_engine("sqlite://")
    with engine.begin() as connection:
        connection.execute(
            sa.text(
                "CREATE TABLE plans ("
                "id VARCHAR(100) PRIMARY KEY, "
                "price_cents INTEGER NOT NULL, "
                "monthly_credits INTEGER NOT NULL)"
            )
        )
        connection.execute(
            sa.text(
                "INSERT INTO plans (id, price_cents, monthly_credits) "
                "VALUES "
                "('starter', 999, 900), "
                "('creator', 1999, 2000), "
                "('pro', 4999, 5500)"
            )
        )

        migration = _load_migration()
        with Operations.context(MigrationContext.configure(connection)):
            migration.upgrade()

        foreign_keys = sa.inspect(connection).get_foreign_keys("plan_prices")
        assert any(
            foreign_key["referred_table"] == "plans"
            and foreign_key["constrained_columns"] == ["plan_id"]
            and foreign_key["referred_columns"] == ["id"]
            for foreign_key in foreign_keys
        )

        rows = connection.execute(
            sa.text(
                "SELECT plan_id, billing_interval, amount_cents, currency, "
                "monthly_credit_release FROM plan_prices "
                "ORDER BY plan_id, billing_interval"
            )
        ).all()
        assert len(rows) == 6
        assert {
            (row.plan_id, row.billing_interval): (
                row.amount_cents,
                row.currency,
                row.monthly_credit_release,
            )
            for row in rows
        } == {
            ("starter", "monthly"): (499, "USD", 499),
            ("starter", "annual"): (4790, "USD", 399),
            ("creator", "monthly"): (1099, "USD", 1099),
            ("creator", "annual"): (10550, "USD", 879),
            ("pro", "monthly"): (1999, "USD", 1999),
            ("pro", "annual"): (19190, "USD", 1599),
        }
        legacy_rows = connection.execute(
            sa.text("SELECT id, price_cents, monthly_credits FROM plans")
        ).all()
        assert {
            row.id: (row.price_cents, row.monthly_credits)
            for row in legacy_rows
        } == {
            "starter": (999, 900),
            "creator": (1999, 2000),
            "pro": (4999, 5500),
        }

        with Operations.context(MigrationContext.configure(connection)):
            migration.downgrade()
        assert "plan_prices" not in sa.inspect(connection).get_table_names()

    engine.dispose()
