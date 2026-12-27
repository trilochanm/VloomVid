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
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import hmac
import json
import logging
from typing import Any
from uuid import NAMESPACE_URL, uuid4, uuid5

import httpx
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.config import settings
from backend.database.models import (
    PaymentOrderDB,
    PaymentWebhookEventDB,
    PlanDB,
    PlanPriceDB,
    UserDB,
    UserSubscriptionDB,
)
from backend.database.repository import (
    CreditRepository,
    PlanRepository,
    SubscriptionRepository,
)
from backend.services.subscription_service import (
    SubscriptionService,
    _as_utc,
    _period_end_expiry_entry_id,
    resolve_monthly_credit_release,
    resolve_plan_concurrency_limit,
)


logger = logging.getLogger(__name__)


class RazorpayConfigurationError(RuntimeError):
    """Raised when Razorpay credentials or webhook secret are not configured."""


class RazorpaySignatureError(ValueError):
    """Raised when a Razorpay payment or webhook HMAC signature is invalid."""


class RazorpayProviderError(RuntimeError):
    """Raised when Razorpay's REST API returns an unexpected error."""


SUPPORTED_CHECKOUT_CURRENCIES = ("USD", "INR")


def convert_usd_cents_to_inr_paise(
    usd_cents: int,
    rate: Decimal | float | str | None = None,
) -> int:
    """
    Convert authoritative USD cents into whole-rupee INR paise (minimum ₹1 = 100 paise)
    so Indian UPI, Netbanking, and Wallets appear cleanly in Razorpay Checkout.
    """
    if usd_cents <= 0:
        raise ValueError("USD amount must be positive.")
    effective_rate = Decimal(
        str(
            rate
            if rate is not None
            else settings.RAZORPAY_USD_TO_INR_RATE
        )
    )
    if effective_rate <= 0:
        raise ValueError("USD-to-INR conversion rate must be positive.")
    usd_dollars = Decimal(int(usd_cents)) / Decimal("100")
    whole_rupees = int(
        (usd_dollars * effective_rate).quantize(
            Decimal("1"),
            rounding=ROUND_HALF_UP,
        )
    )
    return max(100, whole_rupees * 100)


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

    def get_currency_options(self) -> dict[str, Any]:
        return {
            "default_currency": "USD",
            "supported_currencies": list(SUPPORTED_CHECKOUT_CURRENCIES),
            "usd_to_inr_rate": float(settings.RAZORPAY_USD_TO_INR_RATE),
        }

    def create_checkout_order(
        self,
        *,
        user: UserDB,
        plan_id: str,
        billing_interval: str,
        currency: str = "USD",
    ) -> dict[str, Any]:
        if not self.client.is_configured():
            raise RazorpayConfigurationError(
                "Razorpay checkout is not configured on this server."
            )

        if billing_interval not in {"monthly", "annual"}:
            raise ValueError("Billing interval must be 'monthly' or 'annual'.")

        requested_currency = (currency or "USD").strip().upper()
        if requested_currency not in SUPPORTED_CHECKOUT_CURRENCIES:
            raise ValueError("Checkout currency must be 'USD' or 'INR'.")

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

        catalog_currency = active_price.currency.upper()
        if requested_currency == catalog_currency:
            checkout_amount_subunits = active_price.amount_cents
            checkout_currency = catalog_currency
        elif catalog_currency == "USD" and requested_currency == "INR":
            checkout_amount_subunits = convert_usd_cents_to_inr_paise(
                active_price.amount_cents
            )
            checkout_currency = "INR"
        else:
            raise ValueError(
                f"Cannot convert plan price from {catalog_currency} to {requested_currency}."
            )

        internal_order_id = str(uuid4())
        receipt = f"pxp_{internal_order_id.replace('-', '')[:32]}"

        provider_order = self.client.create_order(
            amount_subunits=checkout_amount_subunits,
            currency=checkout_currency,
            receipt=receipt,
            notes={
                "internal_order_id": internal_order_id,
                "user_id": user.id,
                "plan_id": plan.id,
                "billing_interval": billing_interval,
                "currency": checkout_currency,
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
            amount_cents=checkout_amount_subunits,
            currency=checkout_currency,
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
        payload_root = payload.get("payload", {}) or {}
        payment_entity = payload_root.get("payment", {}).get("entity", {}) or {}
        order_entity = payload_root.get("order", {}).get("entity", {}) or {}
        refund_entity = payload_root.get("refund", {}).get("entity", {}) or {}
        dispute_entity = payload_root.get("dispute", {}).get("entity", {}) or {}

        provider_order_id = (
            payment_entity.get("order_id")
            or order_entity.get("id")
            or refund_entity.get("order_id")
            or None
        )
        provider_payment_id = (
            payment_entity.get("id")
            or refund_entity.get("payment_id")
            or dispute_entity.get("payment_id")
            or None
        )

        resolved_event_id = (event_id_header or "").strip() or (
            f"rzp:{event_type}:{provider_order_id or 'none'}:{provider_payment_id or refund_entity.get('id') or dispute_entity.get('id') or hashlib.sha256(raw_body).hexdigest()[:16]}"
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
        elif event_type in {
            "refund.processed",
            "refund.created",
            "payment.dispute.lost",
        } and (provider_payment_id or provider_order_id):
            order = None
            if provider_payment_id:
                order = self.db.scalar(
                    select(PaymentOrderDB).where(
                        PaymentOrderDB.provider_payment_id == provider_payment_id
                    )
                )
            if order is None and provider_order_id:
                order = self.db.scalar(
                    select(PaymentOrderDB).where(
                        PaymentOrderDB.provider_order_id == provider_order_id
                    )
                )
            if order is not None:
                self._handle_order_refund_or_dispute(
                    order_id=order.id,
                    event_type=event_type,
                )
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
            # and expire its remaining unused subscription credits so unused
            # monthly credits never roll over across plan upgrades.
            existing_active = list(
                self.db.scalars(
                    select(UserSubscriptionDB).where(
                        UserSubscriptionDB.user_id == order.user_id,
                        UserSubscriptionDB.status == "active",
                    )
                ).all()
            )
            for active_sub in existing_active:
                self.subscription_service.expire_remaining_credits_for_subscription(
                    active_sub,
                    entry_id=_period_end_expiry_entry_id(active_sub.id),
                    description="Unused subscription credits expired on plan change",
                )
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

    def _handle_order_refund_or_dispute(
        self,
        *,
        order_id: str,
        event_type: str,
    ) -> bool:
        """
        Idempotently mark a refunded/disputed order as ``refunded``, cancel its
        linked active subscription, and claw back remaining unused subscription
        credits (capped at available balance and preserving bonus credits).
        """
        try:
            order = self.db.get(PaymentOrderDB, order_id)
            if order is None:
                return False

            self.credit_repository.create_account(order.user_id)
            self.subscription_service._lock_credit_account(order.user_id)

            self.db.expire(order)
            order = self.db.get(PaymentOrderDB, order_id)
            if order is None:
                self.db.commit()
                return False

            if order.status == "refunded":
                self.db.commit()
                return False

            now = datetime.now(timezone.utc)
            clawback_entry_id = str(
                uuid5(
                    NAMESPACE_URL,
                    f"payment-order-refund-clawback:{order.id}",
                )
            )

            self.subscription_service._ensure_sqlite_outer_transaction()
            with self.db.begin_nested():
                order.status = "refunded"
                order.updated_at = now

                if order.subscription_id:
                    sub = self.subscription_repository.get_by_id(
                        order.subscription_id
                    )
                    if sub is not None:
                        self.subscription_service.expire_remaining_credits_for_subscription(
                            sub,
                            entry_id=clawback_entry_id,
                            entry_type="payment_refund",
                            description=f"Subscription credits reversed ({event_type})",
                        )
                        if sub.status == "active":
                            sub.status = "cancelled"
                            sub.cancelled_at = now
                            sub.updated_at = now

                self.db.flush()

            self.db.commit()
            return True
        except Exception:
            self.db.rollback()
            raise

    def _serialize_subscription_summary(
        self,
        sub: UserSubscriptionDB | None,
    ) -> dict[str, Any] | None:
        if sub is None:
            return None

        plan = self.plan_repository.get_by_id(sub.plan_id)
        linked_order = self.db.scalars(
            select(PaymentOrderDB)
            .where(PaymentOrderDB.subscription_id == sub.id)
            .order_by(PaymentOrderDB.created_at.desc())
        ).first()

        if linked_order is not None:
            billing_interval = linked_order.billing_interval
            amount_cents = linked_order.amount_cents
            currency = linked_order.currency
        else:
            period_days = (
                _as_utc(sub.current_period_end)
                - _as_utc(sub.current_period_start)
            ).days
            billing_interval = (
                "free"
                if sub.plan_id == "free"
                else ("annual" if period_days >= 300 else "monthly")
            )
            amount_cents = plan.price_cents if plan is not None else 0
            currency = "USD"

        monthly_credits = (
            resolve_monthly_credit_release(
                plan,
                self.plan_repository.get_prices_for_plan(plan.id),
            )
            if plan is not None
            else 0
        )
        concurrency_limit = resolve_plan_concurrency_limit(plan)

        return {
            "subscription_id": sub.id,
            "plan_id": sub.plan_id,
            "plan_name": plan.name if plan is not None else sub.plan_id,
            "status": sub.status,
            "billing_interval": billing_interval,
            "amount_cents": amount_cents,
            "currency": currency,
            "monthly_credits": monthly_credits,
            "concurrency_limit": concurrency_limit,
            "started_at": sub.started_at,
            "current_period_start": sub.current_period_start,
            "current_period_end": sub.current_period_end,
            "cancelled_at": sub.cancelled_at,
        }

    def get_user_billing_summary(self, user_id: str) -> dict[str, Any]:
        """
        Return the user's active subscription, latest subscription (including
        expired or cancelled state for renewal prompts), and payment gateway status.
        """
        now = datetime.now(timezone.utc)
        active_sub = self.subscription_repository.get_active_for_user(user_id)
        if (
            active_sub is not None
            and _as_utc(active_sub.current_period_end) <= now
        ):
            self.subscription_service.expire_ended_subscription(
                active_sub.id,
                now=now,
            )
            active_sub = self.subscription_repository.get_active_for_user(
                user_id
            )

        latest_sub = self.db.scalars(
            select(UserSubscriptionDB)
            .where(UserSubscriptionDB.user_id == user_id)
            .order_by(
                UserSubscriptionDB.created_at.desc(),
                UserSubscriptionDB.id.desc(),
            )
        ).first()

        return {
            "razorpay_enabled": self.client.is_configured(),
            "active_subscription": self._serialize_subscription_summary(
                active_sub
            ),
            "latest_subscription": self._serialize_subscription_summary(
                latest_sub
            ),
            "effective_concurrency_limit": (
                self.subscription_service.get_user_concurrency_limit(user_id)
            ),
        }

    def list_user_orders(
        self,
        user_id: str,
        *,
        limit: int = 20,
        offset: int = 0,
    ) -> dict[str, Any]:
        """Return paginated customer-safe payment history for ``user_id``."""
        safe_limit = max(1, min(100, int(limit)))
        safe_offset = max(0, int(offset))

        total = (
            self.db.scalar(
                select(func.count())
                .select_from(PaymentOrderDB)
                .where(PaymentOrderDB.user_id == user_id)
            )
            or 0
        )

        rows = list(
            self.db.scalars(
                select(PaymentOrderDB)
                .where(PaymentOrderDB.user_id == user_id)
                .order_by(
                    PaymentOrderDB.created_at.desc(),
                    PaymentOrderDB.id.desc(),
                )
                .offset(safe_offset)
                .limit(safe_limit)
            ).all()
        )

        plan_ids = {row.plan_id for row in rows}
        plan_names: dict[str, str] = {}
        if plan_ids:
            for plan in self.db.scalars(
                select(PlanDB).where(PlanDB.id.in_(plan_ids))
            ).all():
                plan_names[plan.id] = plan.name

        return {
            "total": int(total),
            "limit": safe_limit,
            "offset": safe_offset,
            "orders": [
                {
                    "order_id": row.id,
                    "razorpay_order_id": row.provider_order_id,
                    "razorpay_payment_id": row.provider_payment_id,
                    "subscription_id": row.subscription_id,
                    "plan_id": row.plan_id,
                    "plan_name": plan_names.get(row.plan_id, row.plan_id),
                    "billing_interval": row.billing_interval,
                    "amount_cents": row.amount_cents,
                    "currency": row.currency,
                    "status": row.status,
                    "created_at": row.created_at,
                    "paid_at": row.paid_at,
                }
                for row in rows
            ],
        }
