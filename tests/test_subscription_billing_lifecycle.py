"""End-to-end tests for Subscription & Billing Lifecycle:
- Automated monthly credit release & period-end expiry sweeps (SubscriptionService + VideoWorker)
- Mid-period plan upgrade non-rollover with bonus-credit preservation
- Signed Razorpay refund & dispute webhooks with source-aware credit clawback
- GET /api/v1/billing/summary & GET /api/v1/billing/orders security, pagination, and lazy expiry
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from backend.api.app import app
from backend.auth.jwt import create_access_token
from backend.auth.password import hash_password
from backend.config import settings
from backend.database.connection import get_db
from backend.database.models import (
    Base,
    CreditLedgerEntryDB,
    PaymentOrderDB,
    PlanDB,
    PlanPriceDB,
    UserSubscriptionDB,
)
from backend.database.repository import CreditRepository
from backend.database.user_repository import UserRepository
from backend.services.razorpay_service import RazorpayClient
from backend.services.subscription_service import SubscriptionService
from backend.worker import VideoWorker


TEST_KEY_ID = "rzp_test_lifecycle_key"
TEST_KEY_SECRET = "rzp_secret_lifecycle_key"
TEST_WEBHOOK_SECRET = "rzp_whsec_lifecycle_key"


def _sign_checkout(order_id: str, payment_id: str, secret: str = TEST_KEY_SECRET) -> str:
    return hmac.new(
        secret.encode("utf-8"),
        f"{order_id}|{payment_id}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def _sign_webhook(raw_body: bytes, secret: str = TEST_WEBHOOK_SECRET) -> str:
    return hmac.new(
        secret.encode("utf-8"),
        raw_body,
        hashlib.sha256,
    ).hexdigest()


@pytest.fixture
def client(db):
    def override_get_db():
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app, raise_server_exceptions=False) as tc:
            yield tc
    finally:
        app.dependency_overrides.pop(get_db, None)


def _seed_plans(db) -> None:
    db.add_all(
        [
            PlanDB(id="free", name="Free", monthly_credits=100, price_cents=0, is_active=True),
            PlanDB(id="starter", name="Starter", monthly_credits=499, price_cents=499, is_active=True),
            PlanDB(id="creator", name="Creator", monthly_credits=2000, price_cents=1099, is_active=True),
            PlanPriceDB(
                id="starter:monthly:v1",
                plan_id="starter",
                billing_interval="monthly",
                amount_cents=499,
                currency="USD",
                monthly_credit_release=499,
                is_active=True,
                version=1,
            ),
            PlanPriceDB(
                id="creator:monthly:v1",
                plan_id="creator",
                billing_interval="monthly",
                amount_cents=1099,
                currency="USD",
                monthly_credit_release=1099,
                is_active=True,
                version=1,
            ),
            PlanPriceDB(
                id="creator:annual:v2",
                plan_id="creator",
                billing_interval="annual",
                amount_cents=10550,
                currency="USD",
                monthly_credit_release=1099,
                is_active=True,
                version=2,
            ),
        ]
    )
    db.commit()


def _create_user_with_bonus(db, bonus_microcredits: int = 10_000):
    user_id = str(uuid4())
    user = UserRepository(db).create(
        user_id=user_id,
        email=f"lifecycle-{user_id[:8]}@example.com",
        password_hash=hash_password("StrongPass123!"),
        is_active=True,
    )
    repo = CreditRepository(db)
    repo.create_account(user.id)
    if bonus_microcredits > 0:
        repo.add_credits(
            user_id=user.id,
            amount_microcredits=bonus_microcredits,
            entry_type="welcome_bonus",
            reference_id=f"welcome:{user.id}",
            description="Welcome bonus",
        )
    db.commit()
    return user, create_access_token(user.id)


def test_annual_subscription_monthly_sweep_releases_cycles_and_preserves_bonus(db):
    _seed_plans(db)
    user, _ = _create_user_with_bonus(db, bonus_microcredits=10_000)
    repo = CreditRepository(db)
    service = SubscriptionService(db)

    t0 = datetime(2026, 1, 15, 12, 0, tzinfo=timezone.utc)
    sub = UserSubscriptionDB(
        id=str(uuid4()),
        user_id=user.id,
        plan_id="creator",
        status="active",
        started_at=t0,
        current_period_start=t0,
        current_period_end=t0 + timedelta(days=365),
    )
    db.add(sub)
    db.commit()

    # Initial cycle 0 release via process_due_subscriptions
    res_c0 = service.process_due_subscriptions(now=t0 + timedelta(hours=1))
    assert res_c0 == {"processed": 1, "expired": 0, "released": 1, "errors": 0}
    assert repo.get_balance(user.id) == 10_000 + 109_900

    # User spends 40,000 microcredits during month 1
    repo.deduct_credits(
        user_id=user.id,
        amount_microcredits=40_000,
        entry_type="generation",
        reference_id="job-month-1",
        description="Video generation",
    )
    db.commit()
    assert repo.get_balance(user.id) == 79_900

    # Month 2 sweep: expires remaining 69,900 cycle-0 credits (preserving 10,000 welcome bonus)
    # and releases 109,900 cycle-1 credits
    t_month2 = datetime(2026, 2, 16, 12, 0, tzinfo=timezone.utc)
    res_c1 = service.process_due_subscriptions(now=t_month2)
    assert res_c1 == {"processed": 1, "expired": 0, "released": 1, "errors": 0}
    assert repo.get_balance(user.id) == 10_000 + 109_900

    # Repeated sweep inside Month 2 is strictly idempotent
    res_c1_repeat = service.process_due_subscriptions(now=t_month2 + timedelta(days=2))
    assert res_c1_repeat == {"processed": 1, "expired": 0, "released": 0, "errors": 0}
    assert repo.get_balance(user.id) == 10_000 + 109_900

    # End of 365-day annual term: expires remaining cycle-1 credits and marks subscription expired
    t_end = t0 + timedelta(days=366)
    res_end = service.process_due_subscriptions(now=t_end)
    assert res_end == {"processed": 1, "expired": 1, "released": 0, "errors": 0}
    db.refresh(sub)
    assert sub.status == "expired"
    assert repo.get_balance(user.id) == 10_000  # Welcome bonus preserved!


def test_video_worker_process_due_subscriptions_isolated_session(tmp_path: Path):
    db_file = tmp_path / "worker_sub_sweep.sqlite"
    engine = create_engine(f"sqlite:///{db_file.as_posix()}")
    Base.metadata.create_all(bind=engine)
    SessionFactory = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    try:
        t_past = datetime.now(timezone.utc) - timedelta(days=35)
        t_ended = datetime.now(timezone.utc) - timedelta(days=5)

        with SessionFactory() as seed_db:
            _seed_plans(seed_db)
            user, _ = _create_user_with_bonus(seed_db, bonus_microcredits=10_000)
            user_id = user.id
            sub_id = str(uuid4())
            sub = UserSubscriptionDB(
                id=sub_id,
                user_id=user_id,
                plan_id="starter",
                status="active",
                started_at=t_past,
                current_period_start=t_past,
                current_period_end=t_ended,
            )
            seed_db.add(sub)
            seed_db.flush()
            SubscriptionService(seed_db)._release_cycle(sub, seed_db.get(PlanDB, "starter"), cycle=0)
            seed_db.commit()

        worker = VideoWorker(db_factory=SessionFactory)
        sweep_1 = worker.process_due_subscriptions()
        assert sweep_1 == {"processed": 1, "expired": 1, "released": 0, "errors": 0}

        sweep_2 = worker.process_due_subscriptions()
        assert sweep_2 == {"processed": 0, "expired": 0, "released": 0, "errors": 0}

        with SessionFactory() as check_db:
            refreshed = check_db.get(UserSubscriptionDB, sub_id)
            assert refreshed is not None
            assert refreshed.status == "expired"
            assert CreditRepository(check_db).get_balance(user_id) == 10_000
    finally:
        engine.dispose()


def test_razorpay_refund_webhook_cancels_subscription_and_claws_back_unused_credits(
    client, db, monkeypatch
):
    monkeypatch.setattr(settings, "RAZORPAY_KEY_ID", TEST_KEY_ID)
    monkeypatch.setattr(settings, "RAZORPAY_KEY_SECRET", TEST_KEY_SECRET)
    monkeypatch.setattr(settings, "RAZORPAY_WEBHOOK_SECRET", TEST_WEBHOOK_SECRET)
    _seed_plans(db)
    user, token = _create_user_with_bonus(db, bonus_microcredits=10_000)

    rzp_order_id = f"order_{uuid4().hex[:12]}"
    rzp_payment_id = f"pay_{uuid4().hex[:12]}"
    monkeypatch.setattr(
        RazorpayClient,
        "create_order",
        lambda self, **kw: {
            "id": rzp_order_id,
            "amount": kw["amount_subunits"],
            "currency": kw["currency"],
        },
    )

    # 1. Purchase monthly Creator ($10.99 = 1,099 credits = 109,900 microcredits)
    create_res = client.post(
        "/api/v1/billing/razorpay/orders",
        headers={"Authorization": f"Bearer {token}"},
        json={"plan_id": "creator", "billing_interval": "monthly"},
    )
    assert create_res.status_code == 200

    verify_res = client.post(
        "/api/v1/billing/razorpay/verify",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "razorpay_order_id": rzp_order_id,
            "razorpay_payment_id": rzp_payment_id,
            "razorpay_signature": _sign_checkout(rzp_order_id, rzp_payment_id),
        },
    )
    assert verify_res.status_code == 200
    assert CreditRepository(db).get_balance(user.id) == 119_900

    # 2. User consumes 30,000 microcredits on a generation before requesting refund
    CreditRepository(db).deduct_credits(
        user_id=user.id,
        amount_microcredits=30_000,
        entry_type="generation",
        reference_id="job-before-refund",
        description="Video generation",
    )
    db.commit()
    assert CreditRepository(db).get_balance(user.id) == 89_900

    # 3. Signed Razorpay refund.processed webhook arrives
    refund_payload = {
        "event": "refund.processed",
        "payload": {
            "refund": {
                "entity": {
                    "id": f"rfnd_{uuid4().hex[:10]}",
                    "payment_id": rzp_payment_id,
                    "amount": 1099,
                    "currency": "USD",
                    "status": "processed",
                }
            }
        },
    }
    raw_refund = json.dumps(refund_payload).encode("utf-8")
    wh_res = client.post(
        "/api/v1/billing/razorpay/webhook",
        content=raw_refund,
        headers={
            "Content-Type": "application/json",
            "X-Razorpay-Signature": _sign_webhook(raw_refund),
            "X-Razorpay-Event-Id": "evt_refund_001",
        },
    )
    assert wh_res.status_code == 200
    assert wh_res.json()["status"] == "processed"

    # Remaining 79,900 Creator credits clawed back; 10,000 welcome bonus preserved!
    assert CreditRepository(db).get_balance(user.id) == 10_000
    order_row = db.scalar(
        select(PaymentOrderDB).where(PaymentOrderDB.provider_order_id == rzp_order_id)
    )
    assert order_row is not None and order_row.status == "refunded"
    sub_row = db.get(UserSubscriptionDB, order_row.subscription_id)
    assert sub_row is not None and sub_row.status == "cancelled"

    # 4. Subsequent dispute/refund webhook on already-refunded order is a safe idempotent no-op
    dispute_payload = {
        "event": "payment.dispute.lost",
        "payload": {
            "dispute": {
                "entity": {
                    "id": f"disp_{uuid4().hex[:10]}",
                    "payment_id": rzp_payment_id,
                }
            }
        },
    }
    raw_dispute = json.dumps(dispute_payload).encode("utf-8")
    wh_dispute = client.post(
        "/api/v1/billing/razorpay/webhook",
        content=raw_dispute,
        headers={
            "Content-Type": "application/json",
            "X-Razorpay-Signature": _sign_webhook(raw_dispute),
            "X-Razorpay-Event-Id": "evt_dispute_002",
        },
    )
    assert wh_dispute.status_code == 200
    assert CreditRepository(db).get_balance(user.id) == 10_000
    ledger_sum = sum(
        e.amount_microcredits for e in CreditRepository(db).get_ledger(user.id)
    )
    assert ledger_sum == 10_000


def test_plan_upgrade_expires_old_plan_credits_and_billing_endpoints_isolate_users(
    client, db, monkeypatch
):
    monkeypatch.setattr(settings, "RAZORPAY_KEY_ID", TEST_KEY_ID)
    monkeypatch.setattr(settings, "RAZORPAY_KEY_SECRET", TEST_KEY_SECRET)
    _seed_plans(db)
    user_a, token_a = _create_user_with_bonus(db, bonus_microcredits=10_000)
    user_b, token_b = _create_user_with_bonus(db, bonus_microcredits=0)

    order_seq = iter(["order_starter_a", "order_creator_a"])
    monkeypatch.setattr(
        RazorpayClient,
        "create_order",
        lambda self, **kw: {
            "id": next(order_seq),
            "amount": kw["amount_subunits"],
            "currency": kw["currency"],
        },
    )

    # Unauthenticated calls rejected
    assert client.get("/api/v1/billing/summary").status_code == 401
    assert client.get("/api/v1/billing/orders").status_code == 401

    # User A buys Starter (49,900 microcredits) -> balance 59,900
    client.post(
        "/api/v1/billing/razorpay/orders",
        headers={"Authorization": f"Bearer {token_a}"},
        json={"plan_id": "starter", "billing_interval": "monthly"},
    )
    client.post(
        "/api/v1/billing/razorpay/verify",
        headers={"Authorization": f"Bearer {token_a}"},
        json={
            "razorpay_order_id": "order_starter_a",
            "razorpay_payment_id": "pay_starter_a",
            "razorpay_signature": _sign_checkout("order_starter_a", "pay_starter_a"),
        },
    )
    assert CreditRepository(db).get_balance(user_a.id) == 59_900

    # User A spends 9,900 microcredits, then upgrades mid-month to Creator (109,900)
    CreditRepository(db).deduct_credits(
        user_id=user_a.id,
        amount_microcredits=9_900,
        entry_type="generation",
        reference_id="job-starter-1",
    )
    db.commit()

    client.post(
        "/api/v1/billing/razorpay/orders",
        headers={"Authorization": f"Bearer {token_a}"},
        json={"plan_id": "creator", "billing_interval": "annual"},
    )
    client.post(
        "/api/v1/billing/razorpay/verify",
        headers={"Authorization": f"Bearer {token_a}"},
        json={
            "razorpay_order_id": "order_creator_a",
            "razorpay_payment_id": "pay_creator_a",
            "razorpay_signature": _sign_checkout("order_creator_a", "pay_creator_a"),
        },
    )
    # Remaining 40,000 Starter credits expired on plan change; 10,000 welcome bonus + 109,900 Creator cycle 0 = 119,900!
    assert CreditRepository(db).get_balance(user_a.id) == 119_900

    # Billing summary reflects Creator annual active plan with concurrency limit 2
    summary_res = client.get(
        "/api/v1/billing/summary",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert summary_res.status_code == 200
    summary = summary_res.json()
    assert summary["razorpay_enabled"] is True
    assert summary["active_subscription"]["plan_id"] == "creator"
    assert summary["active_subscription"]["billing_interval"] == "annual"
    assert summary["active_subscription"]["concurrency_limit"] == 2
    assert summary["effective_concurrency_limit"] == 2

    # Billing orders returns User A's 2 orders without leaking provider_signature
    orders_a = client.get(
        "/api/v1/billing/orders?limit=10&offset=0",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert orders_a.status_code == 200
    orders_body_a = orders_a.json()
    assert orders_body_a["total"] == 2
    assert len(orders_body_a["orders"]) == 2
    assert "provider_signature" not in json.dumps(orders_body_a)

    # User B sees zero orders and no active subscription
    orders_b = client.get(
        "/api/v1/billing/orders",
        headers={"Authorization": f"Bearer {token_b}"},
    )
    assert orders_b.status_code == 200
    assert orders_b.json()["total"] == 0
    assert orders_b.json()["orders"] == []

    # Fast-forward User A's active subscription past period end -> /billing/summary lazily expires it
    active_sub_id = summary["active_subscription"]["subscription_id"]
    active_sub_row = db.get(UserSubscriptionDB, active_sub_id)
    active_sub_row.current_period_end = datetime.now(timezone.utc) - timedelta(minutes=5)
    db.commit()

    expired_summary_res = client.get(
        "/api/v1/billing/summary",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert expired_summary_res.status_code == 200
    expired_summary = expired_summary_res.json()
    assert expired_summary["active_subscription"] is None
    assert expired_summary["latest_subscription"]["status"] == "expired"
    assert expired_summary["effective_concurrency_limit"] == 1
    assert CreditRepository(db).get_balance(user_a.id) == 10_000
    assert (
        client.get(
            "/api/v1/subscriptions/me",
            headers={"Authorization": f"Bearer {token_a}"},
        ).status_code
        == 404
    )
