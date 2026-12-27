"""Isolated security, idempotency, and webhook tests for Razorpay billing."""

from __future__ import annotations

import hashlib
import hmac
import json
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select

from backend.api.app import app
from backend.auth.jwt import create_access_token
from backend.auth.password import hash_password
from backend.config import settings
from backend.database.connection import get_db
from backend.database.models import (
    PaymentOrderDB,
    PaymentWebhookEventDB,
    PlanDB,
    PlanPriceDB,
    UserSubscriptionDB,
)
from backend.database.repository import CreditRepository
from backend.database.user_repository import UserRepository
from backend.services.razorpay_service import RazorpayClient


TEST_KEY_ID = "rzp_test_prismxp_123"
TEST_KEY_SECRET = "rzp_secret_prismxp_456"
TEST_WEBHOOK_SECRET = "rzp_whsec_prismxp_789"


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


def _seed_catalog_and_user(db):
    db.add_all(
        [
            PlanDB(id="free", name="Free", monthly_credits=100, price_cents=0, is_active=True),
            PlanDB(id="creator", name="Creator", monthly_credits=2000, price_cents=1099, is_active=True),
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
    user_id = str(uuid4())
    user = UserRepository(db).create(
        user_id=user_id,
        email=f"rzp-{user_id[:8]}@example.com",
        password_hash=hash_password("StrongPass123!"),
        is_active=True,
    )
    db.commit()
    token = create_access_token(user.id)
    return user, token


def test_razorpay_config_fails_closed_when_unconfigured(client, monkeypatch):
    monkeypatch.setattr(settings, "RAZORPAY_KEY_ID", "")
    monkeypatch.setattr(settings, "RAZORPAY_KEY_SECRET", "")

    res = client.get("/api/v1/billing/razorpay/config")
    assert res.status_code == 200
    assert res.json() == {"enabled": False, "provider": "razorpay", "key_id": None}


def test_razorpay_config_exposes_only_public_key(client, monkeypatch):
    monkeypatch.setattr(settings, "RAZORPAY_KEY_ID", TEST_KEY_ID)
    monkeypatch.setattr(settings, "RAZORPAY_KEY_SECRET", TEST_KEY_SECRET)

    res = client.get("/api/v1/billing/razorpay/config")
    assert res.status_code == 200
    body = res.json()
    assert body == {"enabled": True, "provider": "razorpay", "key_id": TEST_KEY_ID}
    assert TEST_KEY_SECRET not in json.dumps(body)


def test_create_order_and_verify_annual_releases_one_month_only(
    client, db, monkeypatch
):
    monkeypatch.setattr(settings, "RAZORPAY_KEY_ID", TEST_KEY_ID)
    monkeypatch.setattr(settings, "RAZORPAY_KEY_SECRET", TEST_KEY_SECRET)
    user, token = _seed_catalog_and_user(db)

    fake_rzp_order_id = f"order_{uuid4().hex[:14]}"
    captured_create: dict = {}

    def fake_create_order(self, *, amount_subunits, currency, receipt, notes):
        captured_create.update(
            amount_subunits=amount_subunits,
            currency=currency,
            receipt=receipt,
            notes=notes,
        )
        return {"id": fake_rzp_order_id, "amount": amount_subunits, "currency": currency}

    monkeypatch.setattr(RazorpayClient, "create_order", fake_create_order)

    # 1. Create annual Creator order ($105.50 USD = 10550 cents)
    order_res = client.post(
        "/api/v1/billing/razorpay/orders",
        headers={"Authorization": f"Bearer {token}"},
        json={"plan_id": "creator", "billing_interval": "annual"},
    )
    assert order_res.status_code == 200
    order_body = order_res.json()
    assert order_body["razorpay_order_id"] == fake_rzp_order_id
    assert order_body["amount_cents"] == 10550
    assert order_body["currency"] == "USD"
    assert order_body["key_id"] == TEST_KEY_ID
    assert captured_create["amount_subunits"] == 10550
    assert captured_create["currency"] == "USD"

    # 2. Forged signature must fail closed with zero side effects
    bad_verify = client.post(
        "/api/v1/billing/razorpay/verify",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "razorpay_order_id": fake_rzp_order_id,
            "razorpay_payment_id": "pay_forged_001",
            "razorpay_signature": "bad_sig",
        },
    )
    assert bad_verify.status_code == 400
    assert CreditRepository(db).get_balance(user.id) == 0

    # 3. Valid signature activates annual subscription and releases ONLY 1 month (1099 cr = 109_900 microcredits)
    pay_id = f"pay_{uuid4().hex[:14]}"
    sig = _sign_checkout(fake_rzp_order_id, pay_id)
    ok_verify = client.post(
        "/api/v1/billing/razorpay/verify",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "razorpay_order_id": fake_rzp_order_id,
            "razorpay_payment_id": pay_id,
            "razorpay_signature": sig,
        },
    )
    assert ok_verify.status_code == 200
    verify_body = ok_verify.json()
    assert verify_body["status"] == "paid"
    assert verify_body["plan_id"] == "creator"
    assert verify_body["balance_microcredits"] == 109_900
    assert verify_body["balance_credits"] == 1099

    # 4. Repeated verify is strictly idempotent (no double credit grant)
    repeat_verify = client.post(
        "/api/v1/billing/razorpay/verify",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "razorpay_order_id": fake_rzp_order_id,
            "razorpay_payment_id": pay_id,
            "razorpay_signature": sig,
        },
    )
    assert repeat_verify.status_code == 200
    assert repeat_verify.json()["subscription_id"] == verify_body["subscription_id"]
    assert CreditRepository(db).get_balance(user.id) == 109_900
    assert len(CreditRepository(db).get_ledger(user.id)) == 1


def test_webhook_fulfills_order_and_deduplicates_retries(client, db, monkeypatch):
    monkeypatch.setattr(settings, "RAZORPAY_KEY_ID", TEST_KEY_ID)
    monkeypatch.setattr(settings, "RAZORPAY_KEY_SECRET", TEST_KEY_SECRET)
    monkeypatch.setattr(settings, "RAZORPAY_WEBHOOK_SECRET", TEST_WEBHOOK_SECRET)
    user, token = _seed_catalog_and_user(db)

    fake_rzp_order_id = f"order_{uuid4().hex[:14]}"
    monkeypatch.setattr(
        RazorpayClient,
        "create_order",
        lambda self, **kw: {"id": fake_rzp_order_id, "amount": kw["amount_subunits"], "currency": kw["currency"]},
    )

    order_res = client.post(
        "/api/v1/billing/razorpay/orders",
        headers={"Authorization": f"Bearer {token}"},
        json={"plan_id": "creator", "billing_interval": "monthly"},
    )
    assert order_res.status_code == 200

    pay_id = f"pay_{uuid4().hex[:14]}"
    webhook_payload = {
        "event": "payment.captured",
        "payload": {
            "payment": {
                "entity": {
                    "id": pay_id,
                    "order_id": fake_rzp_order_id,
                    "amount": 1099,
                    "currency": "USD",
                    "status": "captured",
                }
            }
        },
    }
    raw = json.dumps(webhook_payload).encode("utf-8")

    # 1. Invalid webhook signature rejected
    bad_wh = client.post(
        "/api/v1/billing/razorpay/webhook",
        content=raw,
        headers={
            "Content-Type": "application/json",
            "X-Razorpay-Signature": "forged",
            "X-Razorpay-Event-Id": "evt_001",
        },
    )
    assert bad_wh.status_code == 400
    assert CreditRepository(db).get_balance(user.id) == 0

    # 2. Valid signed webhook fulfills subscription & credits
    valid_sig = _sign_webhook(raw)
    ok_wh = client.post(
        "/api/v1/billing/razorpay/webhook",
        content=raw,
        headers={
            "Content-Type": "application/json",
            "X-Razorpay-Signature": valid_sig,
            "X-Razorpay-Event-Id": "evt_001",
        },
    )
    assert ok_wh.status_code == 200
    assert ok_wh.json()["status"] == "processed"
    assert CreditRepository(db).get_balance(user.id) == 109_900

    # 3. Duplicate webhook delivery is deduplicated
    dup_wh = client.post(
        "/api/v1/billing/razorpay/webhook",
        content=raw,
        headers={
            "Content-Type": "application/json",
            "X-Razorpay-Signature": valid_sig,
            "X-Razorpay-Event-Id": "evt_001",
        },
    )
    assert dup_wh.status_code == 200
    assert dup_wh.json()["status"] == "duplicate"
    assert CreditRepository(db).get_balance(user.id) == 109_900

    # 4. Subsequent frontend /verify call on the same already-paid order is idempotent
    verify_res = client.post(
        "/api/v1/billing/razorpay/verify",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "razorpay_order_id": fake_rzp_order_id,
            "razorpay_payment_id": pay_id,
            "razorpay_signature": _sign_checkout(fake_rzp_order_id, pay_id),
        },
    )
    assert verify_res.status_code == 200
    assert CreditRepository(db).get_balance(user.id) == 109_900
    active_subs = list(
        db.scalars(
            select(UserSubscriptionDB).where(
                UserSubscriptionDB.user_id == user.id,
                UserSubscriptionDB.status == "active",
            )
        ).all()
    )
    assert len(active_subs) == 1
    assert db.scalar(select(PaymentOrderDB).where(PaymentOrderDB.provider_order_id == fake_rzp_order_id)).status == "paid"
    assert db.scalar(select(PaymentWebhookEventDB).where(PaymentWebhookEventDB.event_id == "evt_001")) is not None


def test_direct_paid_subscription_endpoint_still_fails_closed(client, db):
    user, token = _seed_catalog_and_user(db)
    res = client.post(
        "/api/v1/subscriptions?plan_id=creator",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 503
    assert CreditRepository(db).get_balance(user.id) == 0


def test_inr_upi_checkout_order_converts_server_side_and_verifies_webhook(
    client, db, monkeypatch
):
    from decimal import Decimal

    monkeypatch.setattr(settings, "RAZORPAY_KEY_ID", TEST_KEY_ID)
    monkeypatch.setattr(settings, "RAZORPAY_KEY_SECRET", TEST_KEY_SECRET)
    monkeypatch.setattr(settings, "RAZORPAY_WEBHOOK_SECRET", TEST_WEBHOOK_SECRET)
    monkeypatch.setattr(settings, "RAZORPAY_USD_TO_INR_RATE", Decimal("86.00"))
    user, token = _seed_catalog_and_user(db)

    curr_res = client.get("/api/v1/billing/currencies")
    assert curr_res.status_code == 200
    assert curr_res.json() == {
        "default_currency": "USD",
        "supported_currencies": ["USD", "INR"],
        "usd_to_inr_rate": 86.0,
    }

    fake_rzp_order_id = f"order_inr_{uuid4().hex[:10]}"
    captured_provider: dict = {}

    def fake_create_order(self, *, amount_subunits, currency, receipt, notes):
        captured_provider.update(amount_subunits=amount_subunits, currency=currency)
        return {"id": fake_rzp_order_id, "amount": amount_subunits, "currency": currency}

    monkeypatch.setattr(RazorpayClient, "create_order", fake_create_order)

    # Creator monthly ($10.99 * 86.00 = Rs 945.14 -> whole Rs 945 = 94,500 paise)
    order_res = client.post(
        "/api/v1/billing/razorpay/orders",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "plan_id": "creator",
            "billing_interval": "monthly",
            "currency": "INR",
        },
    )
    assert order_res.status_code == 200
    order_body = order_res.json()
    assert order_body["currency"] == "INR"
    assert order_body["amount_cents"] == 94_500
    assert captured_provider == {"amount_subunits": 94_500, "currency": "INR"}

    # Signed INR UPI payment.captured webhook fulfills the exact same 1,099 monthly credits
    pay_id = f"pay_upi_{uuid4().hex[:10]}"
    wh_payload = {
        "event": "payment.captured",
        "payload": {
            "payment": {
                "entity": {
                    "id": pay_id,
                    "order_id": fake_rzp_order_id,
                    "amount": 94_500,
                    "currency": "INR",
                    "method": "upi",
                    "status": "captured",
                }
            }
        },
    }
    raw = json.dumps(wh_payload).encode("utf-8")
    wh_res = client.post(
        "/api/v1/billing/razorpay/webhook",
        content=raw,
        headers={
            "Content-Type": "application/json",
            "X-Razorpay-Signature": _sign_webhook(raw),
            "X-Razorpay-Event-Id": "evt_inr_upi_001",
        },
    )
    assert wh_res.status_code == 200
    assert wh_res.json()["status"] == "processed"
    assert CreditRepository(db).get_balance(user.id) == 109_900
