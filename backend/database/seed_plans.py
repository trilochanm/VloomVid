from sqlalchemy.orm import Session

from backend.database.connection import SessionLocal
from backend.database.repository import PlanRepository


PLANS = [
    {
        "plan_id": "free",
        "name": "Free",
        "monthly_credits": 100,
        "price_cents": 0,
    },
    {
        "plan_id": "starter",
        "name": "Starter",
        "monthly_credits": 499,
        "price_cents": 499,
    },
    {
        "plan_id": "creator",
        "name": "Creator",
        "monthly_credits": 1099,
        "price_cents": 1099,
    },
    {
        "plan_id": "pro",
        "name": "Pro",
        "monthly_credits": 1999,
        "price_cents": 1999,
    },
]

PLAN_PRICES = [
    {
        "plan_id": "starter",
        "billing_interval": "monthly",
        "amount_cents": 499,
        "monthly_credit_release": 499,
    },
    {
        "plan_id": "starter",
        "billing_interval": "annual",
        "amount_cents": 4790,
        "monthly_credit_release": 499,
    },
    {
        "plan_id": "creator",
        "billing_interval": "monthly",
        "amount_cents": 1099,
        "monthly_credit_release": 1099,
    },
    {
        "plan_id": "creator",
        "billing_interval": "annual",
        "amount_cents": 10550,
        "monthly_credit_release": 1099,
    },
    {
        "plan_id": "pro",
        "billing_interval": "monthly",
        "amount_cents": 1999,
        "monthly_credit_release": 1999,
    },
    {
        "plan_id": "pro",
        "billing_interval": "annual",
        "amount_cents": 19190,
        "monthly_credit_release": 1999,
    },
]


def seed_plans(db: Session | None = None) -> None:
    """
    Create missing plans and interval prices without rewriting existing values.

    Free keeps its existing behavior and does not receive interval prices.
    """

    owns_session = db is None
    session = db if db is not None else SessionLocal()

    try:
        repository = PlanRepository(session)

        created_count = 0
        existing_count = 0
        prices_created_count = 0
        prices_existing_count = 0

        for item in PLANS:

            existing = repository.get_by_id(
                item["plan_id"]
            )

            if existing is not None:
                existing_count += 1
                continue

            repository.create(
                plan_id=item["plan_id"],
                name=item["name"],
                monthly_credits=item["monthly_credits"],
                price_cents=item["price_cents"],
                is_active=True,
            )

            created_count += 1

        for item in PLAN_PRICES:
            existing_prices = repository.get_prices_for_plan(
                item["plan_id"],
                active_only=False,
            )
            if any(
                price.billing_interval == item["billing_interval"]
                for price in existing_prices
            ):
                prices_existing_count += 1
                continue

            repository.create_price(
                **item,
                currency="USD",
                version=1,
            )
            prices_created_count += 1

        print(
            f"Plans created: {created_count}"
        )

        print(
            f"Plans already existed: "
            f"{existing_count}"
        )
        print(f"Plan prices created: {prices_created_count}")
        print(f"Plan prices already existed: {prices_existing_count}")

    finally:
        if owns_session:
            session.close()


if __name__ == "__main__":
    seed_plans()