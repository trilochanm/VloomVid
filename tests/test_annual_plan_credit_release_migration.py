import importlib.util
from pathlib import Path

from alembic.migration import MigrationContext
from alembic.operations import Operations
import pytest
import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError


VERSIONS_DIR = Path(__file__).resolve().parents[1] / "alembic" / "versions"
BASE_MIGRATION_PATH = (
    VERSIONS_DIR / "b6c1e84a7f20_add_interval_specific_plan_prices.py"
)
CORRECTION_MIGRATION_PATH = (
    VERSIONS_DIR / "c42b7a9d1e6f_correct_annual_plan_credit_release.py"
)

LEGACY_PLANS = (
    ("free", "Free", 0, 100),
    ("starter", "Starter", 999, 900),
    ("creator", "Creator", 1999, 2000),
    ("pro", "Pro", 4999, 5500),
)

EXPECTED_PRICES = {
    ("starter", "monthly"): (499, "USD", 499),
    ("starter", "annual"): (4790, "USD", 499),
    ("creator", "monthly"): (1099, "USD", 1099),
    ("creator", "annual"): (10550, "USD", 1099),
    ("pro", "monthly"): (1999, "USD", 1999),
    ("pro", "annual"): (19190, "USD", 1999),
}


def _load_migration(path, module_name):
    spec = importlib.util.spec_from_file_location(module_name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _run_migration(connection, migration, operation):
    with Operations.context(MigrationContext.configure(connection)):
        getattr(migration, operation)()


def _create_catalog(connection):
    connection.execute(
        sa.text(
            "CREATE TABLE plans ("
            "id VARCHAR(100) PRIMARY KEY, "
            "name VARCHAR(100) NOT NULL, "
            "price_cents INTEGER NOT NULL, "
            "monthly_credits INTEGER NOT NULL)"
        )
    )
    connection.execute(
        sa.text(
            "INSERT INTO plans (id, name, price_cents, monthly_credits) "
            "VALUES (:id, :name, :price_cents, :monthly_credits)"
        ),
        [
            {
                "id": plan_id,
                "name": name,
                "price_cents": price,
                "monthly_credits": credits,
            }
            for plan_id, name, price, credits in LEGACY_PLANS
        ],
    )
    base = _load_migration(BASE_MIGRATION_PATH, "base_plan_price_migration")
    _run_migration(connection, base, "upgrade")


def _annual_rows(connection):
    return connection.execute(
        sa.text(
            "SELECT id, plan_id, amount_cents, currency, "
            "monthly_credit_release, is_active, version "
            "FROM plan_prices WHERE billing_interval = 'annual' "
            "ORDER BY plan_id, version"
        )
    ).all()


def _monthly_rows(connection):
    return connection.execute(
        sa.text(
            "SELECT id, plan_id, amount_cents, currency, "
            "monthly_credit_release, is_active, version "
            "FROM plan_prices WHERE billing_interval = 'monthly' "
            "ORDER BY plan_id, version"
        )
    ).all()


def _legacy_rows(connection):
    return connection.execute(
        sa.text(
            "SELECT id, price_cents, monthly_credits FROM plans ORDER BY id"
        )
    ).all()


def _active_catalog(connection):
    rows = connection.execute(
        sa.text(
            "SELECT plan_id, billing_interval, amount_cents, currency, "
            "monthly_credit_release FROM plan_prices "
            "WHERE is_active = 1 ORDER BY plan_id, billing_interval"
        )
    ).all()
    return {
        (row.plan_id, row.billing_interval): (
            row.amount_cents,
            row.currency,
            row.monthly_credit_release,
        )
        for row in rows
    }


def test_annual_credit_release_migration_upgrade_preserves_other_catalog_data():
    engine = sa.create_engine("sqlite://")
    migration = _load_migration(
        CORRECTION_MIGRATION_PATH,
        "annual_credit_release_migration",
    )
    with engine.begin() as connection:
        _create_catalog(connection)
        monthly_before = _monthly_rows(connection)
        legacy_before = _legacy_rows(connection)
        _run_migration(connection, migration, "upgrade")

        assert _active_catalog(connection) == EXPECTED_PRICES
        assert _monthly_rows(connection) == monthly_before
        assert _legacy_rows(connection) == legacy_before

        annual = _annual_rows(connection)
        assert len(annual) == 6
        historical_v1_releases = {
            "starter": 399,
            "creator": 879,
            "pro": 1599,
        }
        for row in annual:
            expected_amount, expected_currency, expected_release = (
                EXPECTED_PRICES[(row.plan_id, "annual")]
            )
            assert row.amount_cents == expected_amount
            assert row.currency == expected_currency
            assert row.version in (1, 2)
            if row.version == 1:
                assert row.monthly_credit_release == historical_v1_releases[row.plan_id]
            else:
                assert row.monthly_credit_release == expected_release
            assert bool(row.is_active) is (row.version == 2)

    engine.dispose()


def test_annual_credit_release_migration_preconditions_fail_before_writes():
    engine = sa.create_engine("sqlite://")
    migration = _load_migration(
        CORRECTION_MIGRATION_PATH,
        "annual_credit_release_preconditions_migration",
    )
    with engine.begin() as connection:
        _create_catalog(connection)
        connection.execute(
            sa.text(
                "UPDATE plan_prices SET monthly_credit_release = 998 "
                "WHERE plan_id = 'creator' AND billing_interval = 'monthly'"
            )
        )
        annual_before = _annual_rows(connection)
        monthly_before = _monthly_rows(connection)
        legacy_before = _legacy_rows(connection)

        with pytest.raises(RuntimeError, match="catalog"):
            _run_migration(connection, migration, "upgrade")

        assert _annual_rows(connection) == annual_before
        assert _monthly_rows(connection) == monthly_before
        assert _legacy_rows(connection) == legacy_before

    engine.dispose()


def test_annual_credit_release_migration_downgrade_and_reupgrade_reuse_history():
    engine = sa.create_engine("sqlite://")
    migration = _load_migration(
        CORRECTION_MIGRATION_PATH,
        "annual_credit_release_reupgrade_migration",
    )
    with engine.begin() as connection:
        _create_catalog(connection)
        _run_migration(connection, migration, "upgrade")
        original_corrected_rows = {
            row.plan_id: row.id for row in _annual_rows(connection) if row.version == 2
        }

        _run_migration(connection, migration, "downgrade")
        assert _active_catalog(connection) == {
            **{
                (plan_id, interval): values
                for (plan_id, interval), values in EXPECTED_PRICES.items()
                if interval == "monthly"
            },
            ("starter", "annual"): (4790, "USD", 399),
            ("creator", "annual"): (10550, "USD", 879),
            ("pro", "annual"): (19190, "USD", 1599),
        }
        assert len(_annual_rows(connection)) == 6
        assert all(not row.is_active for row in _annual_rows(connection) if row.version == 2)

        _run_migration(connection, migration, "upgrade")
        annual = _annual_rows(connection)
        assert len(annual) == 6
        assert {
            row.plan_id: row.id for row in annual if row.version == 2
        } == original_corrected_rows
        assert _active_catalog(connection) == EXPECTED_PRICES

    engine.dispose()


def test_annual_credit_release_migration_respects_unique_active_price_constraint():
    engine = sa.create_engine("sqlite://")
    migration = _load_migration(
        CORRECTION_MIGRATION_PATH,
        "annual_credit_release_unique_migration",
    )
    with engine.begin() as connection:
        _create_catalog(connection)
        _run_migration(connection, migration, "upgrade")
        with pytest.raises(IntegrityError):
            connection.execute(
                sa.text(
                    "INSERT INTO plan_prices "
                    "(id, plan_id, billing_interval, amount_cents, currency, "
                    "monthly_credit_release, is_active, version, created_at, updated_at) "
                    "VALUES ('duplicate-active', 'starter', 'annual', 4790, "
                    "'USD', 499, 1, 3, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
                )
            )

    engine.dispose()


@pytest.mark.parametrize("operation", ("upgrade", "downgrade"))
def test_annual_credit_release_migration_rejects_offline_mode_in_direct_context(
    operation: str,
):
    migration = _load_migration(
        CORRECTION_MIGRATION_PATH,
        f"annual_credit_release_offline_{operation}_migration",
    )
    offline_context = MigrationContext.configure(
        url="sqlite://",
        opts={"as_sql": True},
    )
    with Operations.context(offline_context):
        with pytest.raises(RuntimeError, match="offline --sql mode is not supported"):
            getattr(migration, operation)()
