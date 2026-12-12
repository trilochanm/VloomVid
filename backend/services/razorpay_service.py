"""Razorpay Orders payment gateway integration (USD monthly & annual plans).

Security & idempotency invariants:
- Order amounts and currencies are resolved exclusively from active ``plan_prices``
  rows on the server; client-supplied amounts are never accepted.
- Checkout verification validates HMAC-SHA256(key_secret, f"{order_id}|{payment_id}")
  using constant-time comparison.
- Webhooks validate HMAC-SHA256(webhook_secret, raw_body) against
  ``X-Razorpay-Signature`` and deduplicate deliveries via ``payment_webhook_events``.
- Order fulfillment acquires the per-user credit account lock and is strictly
  idempotent across concurrent ``verify`` + ``webhook`` deliveries.
- Annual subscriptions release credits one month at a time via
  ``SubscriptionService._release_cycle(..., cycle=0)``, preserving Billing v1.0.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
import logging
from typing import Any
from uuid import uuid4

import httpx
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.config import settings
from backend.database.models import (
    PaymentOrderDB,
    PaymentWebhookEventDB,
    PlanPriceDB,
    UserDB,
    UserSubscriptionDB,
)
from backend.database.repository import (
    CreditRepository,
    PlanRepository,
    SubscriptionRepository,
)
from backend.services.subscription_service import SubscriptionService


logger = logging.getLogger(__name__)


class RazorpayConfigurationError(RuntimeError):
    """Raised when Razorpay credentials or webhook secret are not configured."""


class RazorpaySignatureError(ValueError):
    """Raised when a Razorpay payment or webhook HMAC signature is invalid."""


class RazorpayProviderError(RuntimeError):
    """Raised when Razorpay's REST API returns an unexpected error."""


def verify_checkout_signature(
    *,
    razorpay_order_id: str,
    razorpay_payment_id: str,
    razorpay_signature: str,
    key_secret: str,
) -> bool:
    """Verify Razorpay Checkout payment signature using constant-time HMAC-SHA256."""
    if not key_secret or not razorpay_order_id or not razorpay_payment_id or not razorpay_signature:
        return False
    expected = hmac.new(
        key_secret.encode("utf-8"),
        f"{razorpay_order_id}|{razorpay_payment_id}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected, razorpay_signature.strip())


def verify_webhook_signature(
    *,
    raw_body: bytes,
    signature_header: str | None,
    webhook_secret: str,
) -> bool:
    """Verify Razorpay X-Razorpay-Signature header over the raw request body."""
    if not webhook_secret or not signature_header:
        return False
    expected = hmac.new(
        webhook_secret.encode("utf-8"),
        raw_body,
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected, signature_header.strip())


class RazorpayClient:
    """Thin HTTP client for Razorpay Orders API using httpx."""

    def __init__(
        self,
        *,
        key_id: str | None = None,
        key_secret: str | None = None,
        base_url: str | None = None,
        timeout_seconds: float = 15.0,
    ):
        self.key_id = (key_id if key_id is not None else settings.RAZORPAY_KEY_ID).strip()
        self.key_secret = (
            key_secret if key_secret is not None else settings.RAZORPAY_KEY_SECRET
        ).strip()
        self.base_url = (
            base_url if base_url is not None else settings.RAZORPAY_API_BASE_URL
        ).rstrip("/")
        self.timeout_seconds = timeout_seconds

    def is_configured(self) -> bool:
        return bool(self.key_id and self.key_secret)

    def create_order(
        self,
        *,
        amount_subunits: int,
        currency: str,
        receipt: str,
        notes: dict[str, str],
    ) -> dict[str, Any]:
        if not self.is_configured():
            raise RazorpayConfigurationError(
                "Razorpay checkout is not configured on this server."
            )
        try:
            response = httpx.post(
                f"{self.base_url}/orders",
                auth=(self.key_id, self.key_secret),
                json={
                    "amount": amount_subunits,
                    "currency": currency,
                    "receipt": receipt[:40],
                    "notes": notes,
                },
                timeout=self.timeout_seconds,
            )
        except httpx.HTTPError as exc:
            raise RazorpayProviderError(
                f"Failed to contact Razorpay Orders API: {exc}"
            ) from exc

        if response.status_code >= 400:
            raise RazorpayProviderError(
                f"Razorpay Orders API rejected request ({response.status_code})."
            )

        data = response.json()
        if not isinstance(data, dict) or not data.get("id"):
            raise RazorpayProviderError(
                "Razorpay Orders API returned an invalid response."
            )
        return data


class RazorpayBillingService:
    """Orchestrates Razorpay order creation, payment verification, webhooks,
    and atomic idempotent subscription + credit fulfillment."""

    def __init__(self, db: Session, client: RazorpayClient | None = None):
        self.db = db
        self.client = client or RazorpayClient()
        self.plan_repository = PlanRepository(db)
        self.subscription_repository = SubscriptionRepository(db)
        self.credit_repository = CreditRepository(db)
        self.subscription_service = SubscriptionService(db)

    def get_public_config(self) -> dict[str, Any]:
        enabled = self.client.is_configured()
        return {
            "enabled": enabled,
            "provider": "razorpay",
            "key_id": self.client.key_id if enabled else None,
        }

    def create_checkout_order(
        self,
        *,
        user: UserDB,
        plan_id: str,
        billing_interval: str,
    ) -> dict[str, Any]:
        if not self.client.is_configured():
            raise RazorpayConfigurationError(
                "Razorpay checkout is not configured on this server."
            )

        if billing_interval not in {"monthly", "annual"}:
            raise ValueError("Billing interval must be 'monthly' or 'annual'.")

        plan = self.plan_repository.get_by_id(plan_id)
        if plan is None or not plan.is_active:
            raise ValueError(f"Plan not found or inactive: {plan_id}")
        if plan.id == "free":
            raise ValueError("Free plan does not require paid checkout.")

        active_price = self.db.scalar(
            select(PlanPriceDB).where(
                PlanPriceDB.plan_id == plan.id,
                PlanPriceDB.billing_interval == billing_interval,
                PlanPriceDB.is_active.is_(True),
            )
        )
        if active_price is None or active_price.amount_cents <= 0:
            raise ValueError(
                f"No active {billing_interval} price configured for plan {plan.id}."
            )

        internal_order_id = str(uuid4())
        receipt = f"pxp_{internal_order_id.replace('-', '')[:32]}"

        provider_order = self.client.create_order(
            amount_subunits=active_price.amount_cents,
            currency=active_price.currency,
            receipt=receipt,
            notes={
                "internal_order_id": internal_order_id,
                "user_id": user.id,
                "plan_id": plan.id,
                "billing_interval": billing_interval,
            },
        )
        provider_order_id = str(provider_order["id"])

        order_row = PaymentOrderDB(
            id=internal_order_id,
            user_id=user.id,
            plan_id=plan.id,
            plan_price_id=active_price.id,
            billing_interval=billing_interval,
            provider="razorpay",
            provider_order_id=provider_order_id,
            amount_cents=active_price.amount_cents,
            currency=active_price.currency,
            status="created",
        )
        self.db.add(order_row)
        self.db.commit()
        self.db.refresh(order_row)

        return {
            "order_id": order_row.id,
            "razorpay_order_id": order_row.provider_order_id,
            "key_id": self.client.key_id,
            "amount_cents": order_row.amount_cents,
            "currency": order_row.currency,
            "plan_id": plan.id,
            "plan_name": plan.name,
            "billing_interval": order_row.billing_interval,
            "user_email": user.email,
        }

    def verify_and_fulfill_payment(
        self,
        *,
        user: UserDB,
        razorpay_order_id: str,
        razorpay_payment_id: str,
        razorpay_signature: str,
    ) -> dict[str, Any]:
        if not self.client.is_configured():
            raise RazorpayConfigurationError(
                "Razorpay checkout is not configured on this server."
            )

        order = self.db.scalar(
            select(PaymentOrderDB).where(
                PaymentOrderDB.provider_order_id == razorpay_order_id
            )
        )
        if order is None or order.user_id != user.id:
            raise ValueError("Payment order not found.")

        if not verify_checkout_signature(
            razorpay_order_id=razorpay_order_id,
            razorpay_payment_id=razorpay_payment_id,
            razorpay_signature=razorpay_signature,
            key_secret=self.client.key_secret,
        ):
            raise RazorpaySignatureError("Invalid Razorpay payment signature.")

        subscription = self._fulfill_paid_order(
            order_id=order.id,
            provider_payment_id=razorpay_payment_id,
            provider_signature=razorpay_signature,
        )
        balance = self.credit_repository.get_balance(user.id)

        return {
            "status": "paid",
            "order_id": order.id,
            "razorpay_order_id": razorpay_order_id,
            "razorpay_payment_id": razorpay_payment_id,
            "subscription_id": subscription.id,
            "plan_id": subscription.plan_id,
            "current_period_start": subscription.current_period_start,
            "current_period_end": subscription.current_period_end,
            "balance_microcredits": balance,
            "balance_credits": balance // 100,
        }

    def process_webhook(
        self,
        *,
        raw_body: bytes,
        signature_header: str | None,
        event_id_header: str | None,
    ) -> dict[str, Any]:
        webhook_secret = settings.RAZORPAY_WEBHOOK_SECRET.strip()
        if not webhook_secret:
            raise RazorpayConfigurationError(
                "Razorpay webhook secret is not configured on this server."
            )

        if not verify_webhook_signature(
            raw_body=raw_body,
            signature_header=signature_header,
            webhook_secret=webhook_secret,
        ):
            raise RazorpaySignatureError("Invalid Razorpay webhook signature.")

        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("Invalid webhook JSON payload.") from exc

        event_type = str(payload.get("event") or "").strip()
        payment_entity = (
            payload.get("payload", {}).get("payment", {}).get("entity", {}) or {}
        )
        order_entity = (
            payload.get("payload", {}).get("order", {}).get("entity", {}) or {}
        )
        provider_order_id = (
            payment_entity.get("order_id") or order_entity.get("id") or None
        )
        provider_payment_id = payment_entity.get("id") or None

        resolved_event_id = (event_id_header or "").strip() or (
            f"rzp:{event_type}:{provider_order_id or 'none'}:{provider_payment_id or hashlib.sha256(raw_body).hexdigest()[:16]}"
        )

        # Deduplicate webhook deliveries via payment_webhook_events.event_id
        existing_event = self.db.scalar(
            select(PaymentWebhookEventDB).where(
                PaymentWebhookEventDB.event_id == resolved_event_id
            )
        )
        if existing_event is not None:
            return {
                "status": "duplicate",
                "event_id": resolved_event_id,
                "event_type": event_type,
            }

        event_status = "ignored"
        if event_type in {"payment.captured", "order.paid"} and provider_order_id:
            order = self.db.scalar(
                select(PaymentOrderDB).where(
                    PaymentOrderDB.provider_order_id == provider_order_id
                )
            )
            if order is not None:
                # Verify paid amount & currency match our authoritative order
                paid_amount = payment_entity.get("amount") or order_entity.get("amount")
                paid_currency = (
                    payment_entity.get("currency")
                    or order_entity.get("currency")
                    or order.currency
                )
                if paid_amount is not None and int(paid_amount) != order.amount_cents:
                    raise ValueError(
                        "Webhook payment amount does not match order amount."
                    )
                if str(paid_currency).upper() != order.currency.upper():
                    raise ValueError(
                        "Webhook payment currency does not match order currency."
                    )
                self._fulfill_paid_order(
                    order_id=order.id,
                    provider_payment_id=provider_payment_id,
                    provider_signature=None,
                )
                event_status = "processed"
        elif event_type == "payment.failed" and provider_order_id:
            order = self.db.scalar(
                select(PaymentOrderDB).where(
                    PaymentOrderDB.provider_order_id == provider_order_id
                )
            )
            if order is not None and order.status == "created":
                order.status = "failed"
                order.updated_at = datetime.now(timezone.utc)
                self.db.commit()
                event_status = "processed"

        try:
            with self.db.begin_nested():
                self.db.add(
                    PaymentWebhookEventDB(
                        id=str(uuid4()),
                        provider="razorpay",
                        event_id=resolved_event_id,
                        event_type=event_type or "unknown",
                        provider_order_id=provider_order_id,
                        provider_payment_id=provider_payment_id,
                        status=event_status,
                    )
                )
                self.db.flush()
            self.db.commit()
        except IntegrityError:
            self.db.rollback()
            return {
                "status": "duplicate",
                "event_id": resolved_event_id,
                "event_type": event_type,
            }

        return {
            "status": event_status,
            "event_id": resolved_event_id,
            "event_type": event_type,
        }

    def _fulfill_paid_order(
        self,
        *,
        order_id: str,
        provider_payment_id: str | None,
        provider_signature: str | None,
    ) -> UserSubscriptionDB:
        """Atomically and idempotently activate the paid subscription and release
        cycle-0 monthly credits while holding the per-user credit account lock."""
        try:
            order = self.db.get(PaymentOrderDB, order_id)
            if order is None:
                raise ValueError(f"Payment order not found: {order_id}")

            # Serialize concurrent verify + webhook fulfillment per user
            self.credit_repository.create_account(order.user_id)
            self.subscription_service._lock_credit_account(order.user_id)

            # Re-fetch order after acquiring lock
            self.db.expire(order)
            order = self.db.get(PaymentOrderDB, order_id)
            if order is None:
                raise ValueError(f"Payment order not found: {order_id}")

            if order.status == "paid" and order.subscription_id:
                existing_sub = self.subscription_repository.get_by_id(
                    order.subscription_id
                )
                if existing_sub is not None:
                    self.db.commit()
                    return existing_sub

            plan = self.plan_repository.get_by_id(order.plan_id)
            if plan is None:
                raise ValueError(f"Plan not found: {order.plan_id}")

            now = datetime.now(timezone.utc)
            period_days = 365 if order.billing_interval == "annual" else 30
            period_end = now + timedelta(days=period_days)

            # Cancel any existing active subscription (e.g. Free -> Paid upgrade)
            existing_active = list(
                self.db.scalars(
                    select(UserSubscriptionDB).where(
                        UserSubscriptionDB.user_id == order.user_id,
                        UserSubscriptionDB.status == "active",
                    )
                ).all()
            )
            for active_sub in existing_active:
                active_sub.status = "cancelled"
                active_sub.cancelled_at = now
                active_sub.updated_at = now

            subscription = self.subscription_repository.create(
                subscription_id=str(uuid4()),
                user_id=order.user_id,
                plan_id=plan.id,
                started_at=now,
                current_period_start=now,
                current_period_end=period_end,
                status="active",
            )

            # Release cycle-0 monthly credits (annual plans release 1 month at a time)
            self.subscription_service._release_cycle(
                subscription,
                plan,
                cycle=0,
            )

            order.status = "paid"
            if provider_payment_id:
                order.provider_payment_id = provider_payment_id
            if provider_signature:
                order.provider_signature = provider_signature
            order.subscription_id = subscription.id
            order.paid_at = now
            order.updated_at = now

            self.db.commit()
            self.db.refresh(subscription)
            return subscription
        except Exception:
            self.db.rollback()
            raise
