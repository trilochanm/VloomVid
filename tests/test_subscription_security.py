from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from backend.api.app import app
from backend.auth.dependencies import get_current_user
from backend.config import settings
from backend.database.connection import get_db
from backend.database.models import (
    CreditLedgerEntryDB,
    ModelPricingDB,
    PlanDB,
    UserCreditAccountDB,
    UserDB,
    UserSubscriptionDB,
)
from backend.services.subscription_service import SubscriptionService
from backend.services.video_creation_service import VideoCreationService


USER_ID = "subscription-security-test-user"
SUBSCRIPTION_PLAN_ID = "starter"


@pytest.fixture
def client(db):
    previous_overrides = app.dependency_overrides.copy()

    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_overrides)


@pytest.fixture
def authenticated_client(client):
    user = UserDB(
        id=USER_ID,
        email="subscription-security@example.com",
        password_hash=None,
    )
    app.dependency_overrides[get_current_user] = lambda: user
    return client, user


def add_plan(
    db,
    *,
    plan_id: str,
    name: str,
    monthly_credits: int,
    price_cents: int,
) -> None:
    db.add(
        PlanDB(
            id=plan_id,
            name=name,
            monthly_credits=monthly_credits,
            price_cents=price_cents,
            is_active=True,
        )
    )
    db.commit()


@pytest.mark.parametrize(
    ("plan_id", "name", "monthly_credits", "price_cents"),
    [
        ("starter", "Starter", 499, 499),
        ("creator", "Creator", 1099, 1099),
        ("pro", "Pro", 1999, 1999),
    ],
)
def test_paid_plan_requests_fail_closed_without_side_effects(
    db,
    authenticated_client,
    plan_id,
    name,
    monthly_credits,
    price_cents,
):
    client, user = authenticated_client
    add_plan(
        db,
        plan_id=plan_id,
        name=name,
        monthly_credits=monthly_credits,
        price_cents=price_cents,
    )

    response = client.post(
        "/api/v1/subscriptions",
        params={"plan_id": plan_id},
        headers={"Authorization": "Bearer ignored-by-test-override"},
    )

    assert response.status_code == 503
    assert response.json()["detail"] == {
        "code": "paid_checkout_unavailable",
        "message": "Paid checkout is temporarily unavailable. Please try again later.",
    }
    assert db.scalars(select(UserSubscriptionDB)).all() == []
    assert db.get(UserCreditAccountDB, user.id) is None
    assert db.scalars(select(CreditLedgerEntryDB)).all() == []


def test_zero_price_non_free_plan_fails_closed(
    db,
    authenticated_client,
):
    client, _ = authenticated_client
    add_plan(
        db,
        plan_id="trial",
        name="Trial",
        monthly_credits=100,
        price_cents=0,
    )

    response = client.post(
        "/api/v1/subscriptions",
        params={"plan_id": "trial"},
    )

    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "paid_checkout_unavailable"
    assert db.scalars(select(UserSubscriptionDB)).all() == []
    assert db.scalars(select(CreditLedgerEntryDB)).all() == []


def test_forged_payment_success_claim_does_not_activate_paid_plan(
    db,
    authenticated_client,
):
    client, _ = authenticated_client
    add_plan(
        db,
        plan_id="starter",
        name="Starter",
        monthly_credits=499,
        price_cents=499,
    )

    response = client.post(
        "/api/v1/subscriptions",
        params={
            "plan_id": "starter",
            "payment_success": "true",
            "payment_verified": "true",
        },
        json={
            "payment_success": True,
            "payment_verified": True,
        },
    )

    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "paid_checkout_unavailable"
    assert db.scalars(select(UserSubscriptionDB)).all() == []
    assert db.get(UserCreditAccountDB, USER_ID) is None
    assert db.scalars(select(CreditLedgerEntryDB)).all() == []


def test_rejected_paid_request_preserves_existing_credit_balance_and_ledger(
    db,
    authenticated_client,
):
    client, user = authenticated_client
    add_plan(
        db,
        plan_id="starter",
        name="Starter",
        monthly_credits=499,
        price_cents=499,
    )
    db.add(
        UserCreditAccountDB(
            user_id=user.id,
            balance_microcredits=12345,
        )
    )
    db.add(
        CreditLedgerEntryDB(
            id="existing-welcome-entry",
            user_id=user.id,
            amount_microcredits=12345,
            entry_type="welcome_bonus",
            reference_id=f"welcome_{user.id}",
            description="Existing test ledger entry",
        )
    )
    db.commit()

    response = client.post(
        "/api/v1/subscriptions",
        params={"plan_id": "starter"},
    )

    assert response.status_code == 503
    account = db.get(UserCreditAccountDB, user.id)
    assert account is not None
    assert account.balance_microcredits == 12345
    ledger = db.scalars(
        select(CreditLedgerEntryDB).where(
            CreditLedgerEntryDB.user_id == user.id
        )
    ).all()
    assert [(entry.id, entry.amount_microcredits) for entry in ledger] == [
        ("existing-welcome-entry", 12345)
    ]


def test_free_plan_retains_existing_subscription_and_credit_behavior(
    db,
    authenticated_client,
):
    client, user = authenticated_client
    add_plan(
        db,
        plan_id="free",
        name="Free",
        monthly_credits=100,
        price_cents=0,
    )

    response = client.post(
        "/api/v1/subscriptions",
        params={"plan_id": "free"},
    )

    assert response.status_code == 200
    subscription_id = response.json()["subscription_id"]
    assert response.json()["status"] == "active"

    account = db.get(UserCreditAccountDB, user.id)
    assert account is not None
    assert account.balance_microcredits == 100 * 100
    entries = db.scalars(
        select(CreditLedgerEntryDB).where(
            CreditLedgerEntryDB.user_id == user.id
        )
    ).all()
    assert len(entries) == 1
    assert entries[0].entry_type == "subscription"
    assert entries[0].reference_id == subscription_id


def test_existing_subscription_retrieval_is_unchanged(
    db,
    authenticated_client,
):
    client, user = authenticated_client
    now = datetime.now(timezone.utc)
    subscription = UserSubscriptionDB(
        id="existing-active-subscription",
        user_id=user.id,
        plan_id="starter",
        status="active",
        started_at=now,
        current_period_start=now,
        current_period_end=now + timedelta(days=30),
    )
    db.add(subscription)
    db.commit()

    response = client.get("/api/v1/subscriptions/me")

    assert response.status_code == 200
    assert response.json()["subscription_id"] == subscription.id
    assert response.json()["status"] == "active"
    assert db.get(UserSubscriptionDB, subscription.id).status == "active"


def test_existing_credit_balance_retrieval_is_unchanged(
    db,
    authenticated_client,
):
    client, user = authenticated_client
    db.add(
        UserCreditAccountDB(
            user_id=user.id,
            balance_microcredits=12345,
        )
    )
    db.commit()

    response = client.get("/api/v1/credits/me")

    assert response.status_code == 200
    assert response.json()["balance_microcredits"] == 12345
    assert response.json()["balance_credits"] == 123.45


def test_unauthenticated_subscription_request_keeps_authentication_rejection(
    client,
    db,
):
    add_plan(
        db,
        plan_id="starter",
        name="Starter",
        monthly_credits=499,
        price_cents=499,
    )

    response = client.post(
        "/api/v1/subscriptions",
        params={"plan_id": "starter"},
    )

    assert response.status_code == 401


def test_free_subscription_transaction_still_rolls_back_on_credit_failure(
    db,
    monkeypatch,
):
    add_plan(
        db,
        plan_id="free",
        name="Free",
        monthly_credits=100,
        price_cents=0,
    )
    service = SubscriptionService(db)

    def fail_credit_grant(**kwargs):
        raise RuntimeError("Simulated credit failure")

    monkeypatch.setattr(
        service.credit_repository,
        "add_credits",
        fail_credit_grant,
    )

    with pytest.raises(RuntimeError, match="Simulated credit failure"):
        service.create_subscription(
            user_id=USER_ID,
            plan_id="free",
        )

    assert db.scalars(select(UserSubscriptionDB)).all() == []
    assert db.get(UserCreditAccountDB, USER_ID) is None
    assert db.scalars(select(CreditLedgerEntryDB)).all() == []


def test_video_job_creation_still_works_with_isolated_pricing(
    db,
    monkeypatch,
):
    monkeypatch.setattr(settings, "VIDEO_MAX_JOB_COST_USD", 5.0)
    monkeypatch.setattr(settings, "VIDEO_MAX_USER_MONTHLY_COST_USD", 20.0)
    db.add(
        ModelPricingDB(
            id="security-test-wan-pricing",
            provider="fal",
            model="fal-ai/wan-25-preview/text-to-video",
            input_type="text",
            output_type="video",
            billing_unit="second",
            billing_quantity=1,
            price_usd_micros=50000,
            generation_mode="text-to-video",
            pricing_parameters={"rates": {"480p": 50000}},
            is_active=True,
        )
    )
    db.add(
        UserCreditAccountDB(
            user_id=USER_ID,
            balance_microcredits=20000,
        )
    )
    db.commit()

    job, customer_value, charged_microcredits = (
        VideoCreationService(db).create_video_job(
            user_id=USER_ID,
            prompt="Isolated regression test",
            provider="fal",
            model="fal-ai/wan-25-preview/text-to-video",
            duration_seconds=5,
            generation_settings={
                "resolution": "480p",
                "aspect_ratio": "16:9",
            },
        )
    )

    assert job.status == "queued"
    assert customer_value == Decimal("0.500000")
    assert charged_microcredits == 5000
    assert db.get(UserCreditAccountDB, USER_ID).balance_microcredits == 15000
