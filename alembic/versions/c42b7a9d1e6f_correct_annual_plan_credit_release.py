"""correct annual plan monthly credit releases"""

from datetime import datetime, timezone
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c42b7a9d1e6f"
down_revision: Union[str, Sequence[str], None] = "b6c1e84a7f20"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


CORRECTIONS = (
    ("starter", 4790, 399, 499, 499),
    ("creator", 10550, 879, 1099, 1099),
    ("pro", 19190, 1599, 1999, 1999),
)

FREE_PLAN_ID = "free"


def _tables():
    plans = sa.table(
        "plans",
        sa.column("id", sa.String(length=100)),
    )
    prices = sa.table(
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
    return plans, prices


def _all_prices(connection, prices, plan_id, interval):
    return connection.execute(
        sa.select(prices)
        .where(
            prices.c.plan_id == plan_id,
            prices.c.billing_interval == interval,
        )
        .order_by(prices.c.version)
    ).mappings().all()


def _validate_catalog(connection, plans, prices, *, corrected_annual):
    expected_active = {
        (plan_id, "monthly"): (monthly_release, "USD", monthly_release)
        for plan_id, _, _, _, monthly_release in CORRECTIONS
    }
    expected_active.update(
        {
            (plan_id, "annual"): (
                amount_cents,
                "USD",
                annual_release if corrected_annual else old_release,
            )
            for plan_id, amount_cents, old_release, annual_release, _ in CORRECTIONS
        }
    )

    required_plan_ids = {FREE_PLAN_ID, *(item[0] for item in CORRECTIONS)}
    for plan_id in required_plan_ids:
        if connection.execute(
            sa.select(plans.c.id).where(plans.c.id == plan_id)
        ).scalar_one_or_none() is None:
            raise RuntimeError(f"Required plan is missing: {plan_id}")

    active_rows = connection.execute(
        sa.select(prices).where(prices.c.is_active.is_(True))
    ).mappings().all()
    active_by_key = {}
    for row in active_rows:
        key = (row["plan_id"], row["billing_interval"])
        if key in active_by_key:
            raise RuntimeError(
                f"Multiple active prices exist for {key[0]} {key[1]}"
            )
        active_by_key[key] = (
            row["amount_cents"],
            row["currency"],
            row["monthly_credit_release"],
        )

    if active_by_key != expected_active:
        raise RuntimeError(
            "Active plan price catalog does not match expected preconditions"
        )

    for plan_id, *_ in CORRECTIONS:
        for interval in ("monthly", "annual"):
            rows = _all_prices(connection, prices, plan_id, interval)
            versions = [row["version"] for row in rows]
            if (
                any(version is None or version <= 0 for version in versions)
                or len(versions) != len(set(versions))
            ):
                raise RuntimeError(
                    f"Invalid or duplicate price versions for {plan_id} {interval}"
                )
            if len([row for row in rows if row["is_active"]]) != 1:
                raise RuntimeError(
                    f"Expected exactly one active price for {plan_id} {interval}"
                )

    free_prices = connection.execute(
        sa.select(prices.c.id).where(
            prices.c.plan_id == FREE_PLAN_ID,
            prices.c.is_active.is_(True),
        )
    ).all()
    if free_prices:
        raise RuntimeError("Free plan must not have an active interval price")


def _validate_upgrade_state(connection, prices):
    prepared = []
    for plan_id, amount_cents, old_release, new_release, _ in CORRECTIONS:
        rows = _all_prices(connection, prices, plan_id, "annual")
        versions = [row["version"] for row in rows]
        if len(versions) != len(set(versions)):
            raise RuntimeError(
                f"Duplicate annual price versions exist for {plan_id}"
            )

        base_rows = [row for row in rows if row["version"] == 1]
        if len(base_rows) != 1:
            raise RuntimeError(f"Expected annual version 1 for {plan_id}")
        base = base_rows[0]
        if (
            base["id"] != f"{plan_id}:annual:v1"
            or base["amount_cents"] != amount_cents
            or base["currency"] != "USD"
            or base["monthly_credit_release"] != old_release
            or not base["is_active"]
        ):
            raise RuntimeError(
                f"Unexpected active annual version 1 for {plan_id}"
            )

        target_id = f"{plan_id}:annual:v2"
        target_rows = [row for row in rows if row["version"] == 2]
        if len(rows) not in (1, 2) or len(target_rows) > 1:
            raise RuntimeError(
                f"Unexpected annual price history for {plan_id}"
            )

        target = target_rows[0] if target_rows else None
        if target is not None and (
            target["id"] != target_id
            or target["amount_cents"] != amount_cents
            or target["currency"] != "USD"
            or target["monthly_credit_release"] != new_release
            or target["is_active"]
        ):
            raise RuntimeError(
                f"Conflicting annual version 2 exists for {plan_id}"
            )

        id_owner = connection.execute(
            sa.select(prices.c.plan_id, prices.c.billing_interval, prices.c.version)
            .where(prices.c.id == target_id)
        ).first()
        if target is None and id_owner is not None:
            raise RuntimeError(f"Annual price ID is already in use: {target_id}")
        if target is not None and id_owner is None:
            raise RuntimeError(f"Annual price ID lookup failed: {target_id}")

        prepared.append((plan_id, base, target, amount_cents, new_release, target_id))
    return prepared


def _validate_downgrade_state(connection, prices):
    prepared = []
    for plan_id, amount_cents, old_release, new_release, _ in CORRECTIONS:
        rows = _all_prices(connection, prices, plan_id, "annual")
        if len(rows) != 2:
            raise RuntimeError(
                f"Expected annual versions 1 and 2 for {plan_id}"
            )

        by_version = {row["version"]: row for row in rows}
        if set(by_version) != {1, 2}:
            raise RuntimeError(
                f"Unexpected annual versions for {plan_id}"
            )

        previous = by_version[1]
        current = by_version[2]
        if (
            previous["id"] != f"{plan_id}:annual:v1"
            or previous["amount_cents"] != amount_cents
            or previous["currency"] != "USD"
            or previous["monthly_credit_release"] != old_release
            or previous["is_active"]
            or current["id"] != f"{plan_id}:annual:v2"
            or current["amount_cents"] != amount_cents
            or current["currency"] != "USD"
            or current["monthly_credit_release"] != new_release
            or not current["is_active"]
        ):
            raise RuntimeError(
                f"Annual price history no longer matches migration for {plan_id}"
            )
        prepared.append((plan_id, previous, current))
    return prepared


def _is_empty_catalog(connection, plans, prices) -> bool:
    plan_count = connection.execute(
        sa.select(sa.func.count()).select_from(plans)
    ).scalar_one()
    price_count = connection.execute(
        sa.select(sa.func.count()).select_from(prices)
    ).scalar_one()

    if plan_count == 0 and price_count == 0:
        return True
    if plan_count == 0 and price_count > 0:
        raise RuntimeError(
            "Inconsistent plan catalog: 'plans' is empty while "
            f"'plan_prices' contains {price_count} row(s)."
        )
    if plan_count > 0 and price_count == 0:
        raise RuntimeError(
            "Inconsistent plan catalog: 'plans' contains "
            f"{plan_count} row(s) while 'plan_prices' is empty."
        )
    return False


def upgrade() -> None:
    if op.get_context().as_sql:
        raise RuntimeError(
            "Revision c42b7a9d1e6f requires online execution to validate and "
            "update plan_prices safely; offline --sql mode is not supported."
        )

    connection = op.get_bind()
    plans, prices = _tables()

    if _is_empty_catalog(connection, plans, prices):
        return

    _validate_catalog(
        connection,
        plans,
        prices,
        corrected_annual=False,
    )
    prepared = _validate_upgrade_state(connection, prices)
    now = datetime.now(timezone.utc)

    for plan_id, previous, corrected, amount_cents, new_release, target_id in prepared:
        result = connection.execute(
            prices.update()
            .where(
                prices.c.id == previous["id"],
                prices.c.is_active.is_(True),
            )
            .values(is_active=False, updated_at=now)
        )
        if result.rowcount != 1:
            raise RuntimeError(
                f"Could not deactivate annual version 1 for {plan_id}"
            )

        if corrected is None:
            connection.execute(
                prices.insert().values(
                    id=target_id,
                    plan_id=plan_id,
                    billing_interval="annual",
                    amount_cents=amount_cents,
                    currency="USD",
                    monthly_credit_release=new_release,
                    is_active=True,
                    version=2,
                    created_at=now,
                    updated_at=now,
                )
            )
        else:
            result = connection.execute(
                prices.update()
                .where(
                    prices.c.id == corrected["id"],
                    prices.c.is_active.is_(False),
                )
                .values(is_active=True, updated_at=now)
            )
            if result.rowcount != 1:
                raise RuntimeError(
                    f"Could not reactivate annual version 2 for {plan_id}"
                )


def downgrade() -> None:
    if op.get_context().as_sql:
        raise RuntimeError(
            "Revision c42b7a9d1e6f requires online execution to validate and "
            "update plan_prices safely; offline --sql mode is not supported."
        )

    connection = op.get_bind()
    plans, prices = _tables()

    if _is_empty_catalog(connection, plans, prices):
        return

    _validate_catalog(
        connection,
        plans,
        prices,
        corrected_annual=True,
    )
    prepared = _validate_downgrade_state(connection, prices)
    now = datetime.now(timezone.utc)

    for plan_id, previous, current in prepared:
        result = connection.execute(
            prices.update()
            .where(
                prices.c.id == current["id"],
                prices.c.is_active.is_(True),
            )
            .values(is_active=False, updated_at=now)
        )
        if result.rowcount != 1:
            raise RuntimeError(
                f"Could not deactivate annual version 2 for {plan_id}"
            )

        result = connection.execute(
            prices.update()
            .where(
                prices.c.id == previous["id"],
                prices.c.is_active.is_(False),
            )
            .values(is_active=True, updated_at=now)
        )
        if result.rowcount != 1:
            raise RuntimeError(
                f"Could not reactivate annual version 1 for {plan_id}"
            )
