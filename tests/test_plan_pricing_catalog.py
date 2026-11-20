from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from backend.api.app import app
from backend.database.connection import get_db
from backend.database.models import (
    CreditLedgerEntryDB,
    PlanDB,
    PlanPriceDB,
    UserCreditAccountDB,
)
from backend.database.repository import PlanRepository
from backend.database.seed_plans import PLAN_PRICES, seed_plans


EXPECTED_PRICES = {
    ("starter", "monthly"): (499, 499),
    ("starter", "annual"): (4790, 499),
    ("creator", "monthly"): (1099, 1099),
    ("creator", "annual"): (10550, 1099),
    ("pro", "monthly"): (1999, 1999),
    ("pro", "annual"): (19190, 1999),
}


def _insert_legacy_plans(db):
    db.add_all(
        [
            PlanDB(
                id="free",
                name="Free",
                monthly_credits=100,
                price_cents=0,
                is_active=True,
            ),
            PlanDB(
                id="starter",
                name="Starter",
                monthly_credits=900,
                price_cents=999,
                is_active=True,
            ),
            PlanDB(
                id="creator",
                name="Creator",
                monthly_credits=2000,
                price_cents=1999,
                is_active=True,
            ),
            PlanDB(
                id="pro",
                name="Pro",
                monthly_credits=5500,
                price_cents=4999,
                is_active=True,
            ),
        ]
    )
    db.commit()


def test_seed_creates_approved_interval_catalog_without_rewriting_legacy_data(db):
    _insert_legacy_plans(db)
    db.add(
        UserCreditAccountDB(
            user_id="pricing-catalog-user",
            balance_microcredits=12345,
        )
    )
    db.add(
        CreditLedgerEntryDB(
            id="pricing-catalog-ledger",
            user_id="pricing-catalog-user",
            amount_microcredits=12345,
            entry_type="welcome_bonus",
            reference_id="pricing-catalog-user",
        )
    )
    db.commit()

    seed_plans(db)
    seed_plans(db)

    prices = db.scalars(select(PlanPriceDB)).all()
    assert len(prices) == 6
    assert {
        (price.plan_id, price.billing_interval): (
            price.amount_cents,
            price.monthly_credit_release,
        )
        for price in prices
    } == EXPECTED_PRICES
    assert {price.currency for price in prices} == {"USD"}
    assert db.scalars(
        select(PlanPriceDB).where(PlanPriceDB.plan_id == "free")
    ).all() == []

    assert db.get(PlanDB, "starter").price_cents == 999
    assert db.get(PlanDB, "starter").monthly_credits == 900
    assert db.get(PlanDB, "creator").price_cents == 1999
    assert db.get(PlanDB, "pro").price_cents == 4999
    assert db.get(
        UserCreditAccountDB, "pricing-catalog-user"
    ).balance_microcredits == 12345
    assert db.get(CreditLedgerEntryDB, "pricing-catalog-ledger") is not None


def test_seed_does_not_overwrite_existing_catalog_values(db):
    _insert_legacy_plans(db)
    seed_plans(db)

    starter_monthly = db.scalar(
        select(PlanPriceDB).where(
            PlanPriceDB.plan_id == "starter",
            PlanPriceDB.billing_interval == "monthly",
        )
    )
    starter_monthly.amount_cents = 777
    db.commit()

    seed_plans(db)

    assert db.get(PlanPriceDB, starter_monthly.id).amount_cents == 777


def test_repository_rejects_invalid_interval_and_missing_plan(db):
    repository = PlanRepository(db)
    with pytest.raises(ValueError, match="Billing interval"):
        repository.create_price(
            plan_id="missing",
            billing_interval="weekly",
            amount_cents=100,
            monthly_credit_release=1,
        )

    with pytest.raises(ValueError, match="Plan not found"):
        repository.create_price(
            plan_id="missing",
            billing_interval="monthly",
            amount_cents=100,
            monthly_credit_release=1,
        )


def test_repository_and_database_reject_invalid_price_values(db):
    _insert_legacy_plans(db)
    repository = PlanRepository(db)

    with pytest.raises(ValueError, match="greater than zero"):
        repository.create_price(
            plan_id="starter",
            billing_interval="monthly",
            amount_cents=0,
            monthly_credit_release=1,
        )

    with pytest.raises(ValueError, match="cannot be negative"):
        repository.create_price(
            plan_id="starter",
            billing_interval="monthly",
            amount_cents=100,
            monthly_credit_release=-1,
        )

    with pytest.raises(IntegrityError):
        db.add(
            PlanPriceDB(
                id="invalid-interval",
                plan_id="starter",
                billing_interval="weekly",
                amount_cents=100,
                currency="USD",
                monthly_credit_release=1,
                version=1,
            )
        )
        db.commit()
    db.rollback()


def test_active_plan_interval_is_unique(db):
    _insert_legacy_plans(db)
    repository = PlanRepository(db)
    repository.create_price(
        plan_id="starter",
        billing_interval="monthly",
        amount_cents=499,
        monthly_credit_release=499,
    )

    with pytest.raises(IntegrityError):
        repository.create_price(
            plan_id="starter",
            billing_interval="monthly",
            amount_cents=500,
            monthly_credit_release=500,
        )
    db.rollback()


def test_plan_api_preserves_legacy_fields_and_adds_interval_prices(db):
    _insert_legacy_plans(db)
    seed_plans(db)

    def override_get_db():
        yield db

    previous_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            response = client.get("/api/v1/plans")
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_overrides)

    assert response.status_code == 200
    plans = {plan["id"]: plan for plan in response.json()}
    assert plans["starter"]["price_cents"] == 999
    assert plans["starter"]["monthly_credits"] == 900
    assert plans["starter"]["price_usd"] == 9.99
    assert {
        (price["billing_interval"], price["amount_cents"], price["currency"])
        for price in plans["starter"]["prices"]
    } == {
        ("monthly", 499, "USD"),
        ("annual", 4790, "USD"),
    }
    assert plans["free"]["prices"] == []


def test_approved_seed_configuration_matches_catalog_values():
    assert {
        (item["plan_id"], item["billing_interval"]): (
            item["amount_cents"],
            item["monthly_credit_release"],
        )
        for item in PLAN_PRICES
    } == EXPECTED_PRICES
