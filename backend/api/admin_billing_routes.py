"""Administrative Billing, Revenue, Subscriptions, Webhooks & Plan Catalog APIs.

Security & governance invariants:
- Strictly protected by ``require_admin_user`` RBAC dependency.
- Never exposes ``RAZORPAY_KEY_SECRET``, ``RAZORPAY_WEBHOOK_SECRET``, or
  ``PaymentOrderDB.provider_signature``.
- Every administrative state mutation records an immutable ``AdminAuditLogDB``
  entry in the same database commit.
- Plan catalog mutations enforce Billing v1.0 invariants: non-free plans must
  have positive pricing (no zero-dollar paid bypass), and annual interval prices
  always use the exact same ``monthly_credit_release`` as the monthly interval.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
import re
from typing import Literal, Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from backend.auth.dependencies import require_admin_user
from backend.config import settings
from backend.database.connection import get_db
from backend.database.models import (
    AdminAuditLogDB,
    PaymentOrderDB,
    PaymentWebhookEventDB,
    PlanDB,
    PlanPriceDB,
    UserDB,
    UserSubscriptionDB,
)
from backend.services.subscription_service import (
    SubscriptionService,
    _as_utc,
    resolve_monthly_credit_release,
    resolve_plan_concurrency_limit,
)


PLAN_ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]{1,48}$")

router = APIRouter(
    prefix="/api/v1/admin/billing",
    tags=["admin-billing"],
    dependencies=[Depends(require_admin_user)],
)


class AdminSweepSubscriptionsRequest(BaseModel):
    reason: str = Field(
        default="Manual administrative subscription lifecycle sweep",
        min_length=5,
        max_length=500,
    )
    batch_size: int = Field(default=100, ge=1, le=500)


class AdminCreatePlanRequest(BaseModel):
    id: str = Field(..., min_length=2, max_length=50)
    name: str = Field(..., min_length=2, max_length=100)
    monthly_credit_release: int = Field(..., ge=1, le=10_000_000)
    monthly_amount_cents: int = Field(..., ge=1, le=100_000_000)
    annual_amount_cents: Optional[int] = Field(default=None, ge=1, le=100_000_000)
    currency: str = Field(default="USD", min_length=3, max_length=3)
    is_active: bool = True
    reason: str = Field(..., min_length=5, max_length=500)


class AdminUpdatePlanRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=100)
    is_active: Optional[bool] = None
    monthly_credit_release: Optional[int] = Field(default=None, ge=0, le=10_000_000)
    monthly_amount_cents: Optional[int] = Field(default=None, ge=1, le=100_000_000)
    annual_amount_cents: Optional[int] = Field(default=None, ge=1, le=100_000_000)
    disable_annual: bool = False
    currency: str = Field(default="USD", min_length=3, max_length=3)
    reason: str = Field(..., min_length=5, max_length=500)


def _validate_currency(code: str) -> str:
    cleaned = (code or "").strip().upper()
    if len(cleaned) != 3 or not cleaned.isalpha():
        raise ValueError("Currency must be a 3-letter uppercase ISO code (e.g. USD).")
    return cleaned


def _rotate_interval_price(
    db: Session,
    *,
    plan_id: str,
    billing_interval: Literal["monthly", "annual"],
    amount_cents: int,
    currency: str,
    monthly_credit_release: int,
    now: datetime,
) -> PlanPriceDB:
    """Deactivate any current active interval price (if changed) and publish a
    new versioned PlanPriceDB row while satisfying uq_plan_prices_active_interval."""
    current_active = db.scalar(
        select(PlanPriceDB).where(
            PlanPriceDB.plan_id == plan_id,
            PlanPriceDB.billing_interval == billing_interval,
            PlanPriceDB.is_active.is_(True),
        )
    )
    if (
        current_active is not None
        and current_active.amount_cents == amount_cents
        and current_active.currency == currency
        and current_active.monthly_credit_release == monthly_credit_release
    ):
        return current_active

    if current_active is not None:
        current_active.is_active = False
        current_active.updated_at = now
        db.flush()

    max_version = (
        db.scalar(
            select(func.max(PlanPriceDB.version)).where(
                PlanPriceDB.plan_id == plan_id,
                PlanPriceDB.billing_interval == billing_interval,
            )
        )
        or 0
    )
    next_version = int(max_version) + 1
    candidate_id = f"{plan_id}:{billing_interval}:v{next_version}"
    if db.get(PlanPriceDB, candidate_id) is not None:
        candidate_id = f"{candidate_id}:{uuid4().hex[:6]}"

    new_price = PlanPriceDB(
        id=candidate_id,
        plan_id=plan_id,
        billing_interval=billing_interval,
        amount_cents=amount_cents,
        currency=currency,
        monthly_credit_release=monthly_credit_release,
        is_active=True,
        version=next_version,
        created_at=now,
        updated_at=now,
    )
    db.add(new_price)
    db.flush()
    return new_price


def _serialize_plan_for_admin(db: Session, plan: PlanDB) -> dict:
    prices = list(
        db.scalars(
            select(PlanPriceDB)
            .where(PlanPriceDB.plan_id == plan.id)
            .order_by(PlanPriceDB.billing_interval.asc(), PlanPriceDB.version.desc())
        ).all()
    )
    active_prices = [p for p in prices if p.is_active]
    active_sub_count = (
        db.scalar(
            select(func.count(UserSubscriptionDB.id)).where(
                UserSubscriptionDB.plan_id == plan.id,
                UserSubscriptionDB.status == "active",
            )
        )
        or 0
    )
    effective_monthly_release = resolve_monthly_credit_release(plan, active_prices)
    return {
        "id": plan.id,
        "name": plan.name,
        "monthly_credits": plan.monthly_credits,
        "effective_monthly_credit_release": effective_monthly_release,
        "price_cents": plan.price_cents,
        "is_active": bool(plan.is_active),
        "concurrency_limit": resolve_plan_concurrency_limit(plan),
        "active_subscriber_count": int(active_sub_count),
        "created_at": plan.created_at,
        "active_prices": [
            {
                "id": p.id,
                "billing_interval": p.billing_interval,
                "amount_cents": p.amount_cents,
                "currency": p.currency,
                "monthly_credit_release": p.monthly_credit_release,
                "version": p.version,
                "is_active": bool(p.is_active),
                "updated_at": p.updated_at,
            }
            for p in active_prices
        ],
        "price_history": [
            {
                "id": p.id,
                "billing_interval": p.billing_interval,
                "amount_cents": p.amount_cents,
                "currency": p.currency,
                "monthly_credit_release": p.monthly_credit_release,
                "version": p.version,
                "is_active": bool(p.is_active),
                "created_at": p.created_at,
                "updated_at": p.updated_at,
            }
            for p in prices
        ],
    }


@router.get("/overview")
def get_admin_billing_overview(
    db: Session = Depends(get_db),
    _current_admin: UserDB = Depends(require_admin_user),
):
    """Return aggregate revenue, order status, subscription, and webhook metrics."""
    now = datetime.now(timezone.utc)
    cutoff_30d = now - timedelta(days=30)
    inr_rate = Decimal(str(settings.RAZORPAY_USD_TO_INR_RATE))

    def _to_usd_cents(subunits: int, currency_code: str) -> int:
        if (currency_code or "USD").upper() == "INR" and inr_rate > 0:
            return int(
                (Decimal(int(subunits)) / inr_rate).quantize(
                    Decimal("1"),
                    rounding=ROUND_HALF_UP,
                )
            )
        return int(subunits)

    paid_by_curr_rows = db.execute(
        select(
            PaymentOrderDB.currency,
            func.count(PaymentOrderDB.id),
            func.coalesce(func.sum(PaymentOrderDB.amount_cents), 0),
        )
        .where(PaymentOrderDB.status == "paid")
        .group_by(PaymentOrderDB.currency)
    ).all()
    paid_orders_count = 0
    paid_cents_int = 0
    paid_revenue_by_currency: dict[str, int] = {}
    for curr, cnt, amt in paid_by_curr_rows:
        code = (curr or "USD").upper()
        paid_orders_count += int(cnt or 0)
        paid_revenue_by_currency[code] = int(amt or 0)
        paid_cents_int += _to_usd_cents(int(amt or 0), code)

    refunded_by_curr_rows = db.execute(
        select(
            PaymentOrderDB.currency,
            func.count(PaymentOrderDB.id),
            func.coalesce(func.sum(PaymentOrderDB.amount_cents), 0),
        )
        .where(PaymentOrderDB.status == "refunded")
        .group_by(PaymentOrderDB.currency)
    ).all()
    refunded_orders_count = 0
    refunded_cents_int = 0
    refunded_by_currency: dict[str, int] = {}
    for curr, cnt, amt in refunded_by_curr_rows:
        code = (curr or "USD").upper()
        refunded_orders_count += int(cnt or 0)
        refunded_by_currency[code] = int(amt or 0)
        refunded_cents_int += _to_usd_cents(int(amt or 0), code)

    failed_orders_count = (
        db.scalar(
            select(func.count(PaymentOrderDB.id)).where(
                PaymentOrderDB.status == "failed"
            )
        )
        or 0
    )
    pending_orders_count = (
        db.scalar(
            select(func.count(PaymentOrderDB.id)).where(
                PaymentOrderDB.status == "created"
            )
        )
        or 0
    )

    paid_30d_rows = db.execute(
        select(
            PaymentOrderDB.currency,
            func.coalesce(func.sum(PaymentOrderDB.amount_cents), 0),
        )
        .where(
            PaymentOrderDB.status == "paid",
            PaymentOrderDB.created_at >= cutoff_30d,
        )
        .group_by(PaymentOrderDB.currency)
    ).all()
    paid_revenue_30d_cents = sum(
        _to_usd_cents(int(amt or 0), (curr or "USD").upper())
        for curr, amt in paid_30d_rows
    )

    sub_status_rows = db.execute(
        select(UserSubscriptionDB.status, func.count(UserSubscriptionDB.id)).group_by(
            UserSubscriptionDB.status
        )
    ).all()
    sub_counts = {"active": 0, "expired": 0, "cancelled": 0}
    for st, cnt in sub_status_rows:
        if st:
            sub_counts[st] = int(cnt)

    active_by_plan_rows = db.execute(
        select(UserSubscriptionDB.plan_id, func.count(UserSubscriptionDB.id))
        .where(UserSubscriptionDB.status == "active")
        .group_by(UserSubscriptionDB.plan_id)
    ).all()
    active_subscriptions_by_plan = {
        str(pid): int(cnt) for pid, cnt in active_by_plan_rows if pid
    }

    wh_rows = db.execute(
        select(
            PaymentWebhookEventDB.status,
            func.count(PaymentWebhookEventDB.id),
        ).group_by(PaymentWebhookEventDB.status)
    ).all()
    wh_counts = {"processed": 0, "ignored": 0}
    total_webhooks = 0
    for st, cnt in wh_rows:
        c = int(cnt)
        total_webhooks += c
        if st in wh_counts:
            wh_counts[st] = c

    return {
        "currency": "USD",
        "usd_to_inr_rate": float(inr_rate),
        "razorpay_key_configured": bool(
            settings.RAZORPAY_KEY_ID.strip() and settings.RAZORPAY_KEY_SECRET.strip()
        ),
        "razorpay_webhook_configured": bool(
            settings.RAZORPAY_WEBHOOK_SECRET.strip()
        ),
        "paid_orders_count": paid_orders_count,
        "paid_revenue_cents": paid_cents_int,
        "paid_revenue_by_currency": paid_revenue_by_currency,
        "refunded_orders_count": refunded_orders_count,
        "refunded_cents": refunded_cents_int,
        "refunded_by_currency": refunded_by_currency,
        "gross_collected_cents": paid_cents_int + refunded_cents_int,
        "net_revenue_cents": paid_cents_int,
        "paid_revenue_30d_cents": int(paid_revenue_30d_cents),
        "failed_orders_count": int(failed_orders_count),
        "pending_orders_count": int(pending_orders_count),
        "active_subscriptions": sub_counts.get("active", 0),
        "expired_subscriptions": sub_counts.get("expired", 0),
        "cancelled_subscriptions": sub_counts.get("cancelled", 0),
        "active_subscriptions_by_plan": active_subscriptions_by_plan,
        "total_webhook_events": total_webhooks,
        "processed_webhook_events": wh_counts["processed"],
        "ignored_webhook_events": wh_counts["ignored"],
    }


@router.get("/orders")
def list_admin_billing_orders(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    order_status: Optional[str] = Query(default=None, alias="status"),
    plan_id: Optional[str] = Query(default=None),
    billing_interval: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    _current_admin: UserDB = Depends(require_admin_user),
):
    """Paginated administrative payment order directory (never exposes signatures)."""
    conditions = []
    if order_status and order_status.strip():
        conditions.append(PaymentOrderDB.status == order_status.strip().lower())
    if plan_id and plan_id.strip():
        conditions.append(PaymentOrderDB.plan_id == plan_id.strip().lower())
    if billing_interval and billing_interval.strip():
        conditions.append(
            PaymentOrderDB.billing_interval == billing_interval.strip().lower()
        )
    if search and search.strip():
        term = search.strip()
        matching_user_ids = select(UserDB.id).where(
            UserDB.email.contains(term, autoescape=True)
        )
        conditions.append(
            or_(
                PaymentOrderDB.user_id.in_(matching_user_ids),
                PaymentOrderDB.provider_order_id.contains(term, autoescape=True),
                PaymentOrderDB.provider_payment_id.contains(term, autoescape=True),
                PaymentOrderDB.id.contains(term, autoescape=True),
            )
        )

    count_stmt = select(func.count(PaymentOrderDB.id))
    if conditions:
        count_stmt = count_stmt.where(*conditions)
    total = int(db.scalar(count_stmt) or 0)

    stmt = select(PaymentOrderDB)
    if conditions:
        stmt = stmt.where(*conditions)
    rows = list(
        db.scalars(
            stmt.order_by(
                PaymentOrderDB.created_at.desc(),
                PaymentOrderDB.id.desc(),
            )
            .offset(offset)
            .limit(limit)
        ).all()
    )

    user_ids = {r.user_id for r in rows}
    plan_ids = {r.plan_id for r in rows}
    user_emails = (
        {
            u.id: u.email
            for u in db.scalars(select(UserDB).where(UserDB.id.in_(user_ids))).all()
        }
        if user_ids
        else {}
    )
    plan_names = (
        {
            p.id: p.name
            for p in db.scalars(select(PlanDB).where(PlanDB.id.in_(plan_ids))).all()
        }
        if plan_ids
        else {}
    )

    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": [
            {
                "order_id": r.id,
                "user_id": r.user_id,
                "user_email": user_emails.get(r.user_id),
                "plan_id": r.plan_id,
                "plan_name": plan_names.get(r.plan_id, r.plan_id),
                "plan_price_id": r.plan_price_id,
                "billing_interval": r.billing_interval,
                "provider": r.provider,
                "razorpay_order_id": r.provider_order_id,
                "razorpay_payment_id": r.provider_payment_id,
                "subscription_id": r.subscription_id,
                "amount_cents": r.amount_cents,
                "currency": r.currency,
                "status": r.status,
                "created_at": r.created_at,
                "paid_at": r.paid_at,
                "updated_at": r.updated_at,
            }
            for r in rows
        ],
    }


@router.get("/subscriptions")
def list_admin_subscriptions(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    sub_status: Optional[str] = Query(default=None, alias="status"),
    plan_id: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    _current_admin: UserDB = Depends(require_admin_user),
):
    """Paginated administrative subscription directory."""
    conditions = []
    if sub_status and sub_status.strip():
        conditions.append(UserSubscriptionDB.status == sub_status.strip().lower())
    if plan_id and plan_id.strip():
        conditions.append(UserSubscriptionDB.plan_id == plan_id.strip().lower())
    if search and search.strip():
        term = search.strip()
        matching_user_ids = select(UserDB.id).where(
            UserDB.email.contains(term, autoescape=True)
        )
        conditions.append(
            or_(
                UserSubscriptionDB.user_id.in_(matching_user_ids),
                UserSubscriptionDB.id.contains(term, autoescape=True),
            )
        )

    count_stmt = select(func.count(UserSubscriptionDB.id))
    if conditions:
        count_stmt = count_stmt.where(*conditions)
    total = int(db.scalar(count_stmt) or 0)

    stmt = select(UserSubscriptionDB)
    if conditions:
        stmt = stmt.where(*conditions)
    rows = list(
        db.scalars(
            stmt.order_by(
                UserSubscriptionDB.created_at.desc(),
                UserSubscriptionDB.id.desc(),
            )
            .offset(offset)
            .limit(limit)
        ).all()
    )

    user_ids = {r.user_id for r in rows}
    plan_ids = {r.plan_id for r in rows}
    sub_ids = {r.id for r in rows}

    user_emails = (
        {
            u.id: u.email
            for u in db.scalars(select(UserDB).where(UserDB.id.in_(user_ids))).all()
        }
        if user_ids
        else {}
    )
    plans_map = (
        {
            p.id: p
            for p in db.scalars(select(PlanDB).where(PlanDB.id.in_(plan_ids))).all()
        }
        if plan_ids
        else {}
    )
    order_intervals: dict[str, str] = {}
    if sub_ids:
        for ord_row in db.scalars(
            select(PaymentOrderDB).where(PaymentOrderDB.subscription_id.in_(sub_ids))
        ).all():
            if ord_row.subscription_id:
                order_intervals[ord_row.subscription_id] = ord_row.billing_interval

    items = []
    for r in rows:
        plan = plans_map.get(r.plan_id)
        interval = order_intervals.get(r.id)
        if not interval:
            period_days = (
                _as_utc(r.current_period_end) - _as_utc(r.current_period_start)
            ).days
            interval = (
                "free"
                if r.plan_id == "free"
                else ("annual" if period_days >= 300 else "monthly")
            )
        items.append(
            {
                "subscription_id": r.id,
                "user_id": r.user_id,
                "user_email": user_emails.get(r.user_id),
                "plan_id": r.plan_id,
                "plan_name": plan.name if plan is not None else r.plan_id,
                "billing_interval": interval,
                "status": r.status,
                "started_at": r.started_at,
                "current_period_start": r.current_period_start,
                "current_period_end": r.current_period_end,
                "cancelled_at": r.cancelled_at,
                "created_at": r.created_at,
            }
        )

    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": items,
    }


@router.get("/webhooks")
def list_admin_webhook_events(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    event_status: Optional[str] = Query(default=None, alias="status"),
    event_type: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    _current_admin: UserDB = Depends(require_admin_user),
):
    """Paginated Razorpay webhook delivery audit log."""
    conditions = []
    if event_status and event_status.strip():
        conditions.append(
            PaymentWebhookEventDB.status == event_status.strip().lower()
        )
    if event_type and event_type.strip():
        conditions.append(
            PaymentWebhookEventDB.event_type == event_type.strip()
        )

    count_stmt = select(func.count(PaymentWebhookEventDB.id))
    if conditions:
        count_stmt = count_stmt.where(*conditions)
    total = int(db.scalar(count_stmt) or 0)

    stmt = select(PaymentWebhookEventDB)
    if conditions:
        stmt = stmt.where(*conditions)
    rows = list(
        db.scalars(
            stmt.order_by(PaymentWebhookEventDB.created_at.desc())
            .offset(offset)
            .limit(limit)
        ).all()
    )

    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": [
            {
                "id": r.id,
                "provider": r.provider,
                "event_id": r.event_id,
                "event_type": r.event_type,
                "provider_order_id": r.provider_order_id,
                "provider_payment_id": r.provider_payment_id,
                "status": r.status,
                "received_at": r.created_at,
            }
            for r in rows
        ],
    }


@router.post("/sweep-subscriptions")
def trigger_admin_subscription_sweep(
    payload: AdminSweepSubscriptionsRequest,
    db: Session = Depends(get_db),
    current_admin: UserDB = Depends(require_admin_user),
):
    """Run an immediate subscription expiry & monthly release sweep (audited)."""
    summary = SubscriptionService(db).process_due_subscriptions(
        batch_size=payload.batch_size
    )
    db.add(
        AdminAuditLogDB(
            id=str(uuid4()),
            admin_user_id=current_admin.id,
            target_user_id=None,
            action="admin.billing.sweep_subscriptions",
            reason=payload.reason.strip(),
            outcome="success",
            details={"batch_size": payload.batch_size, **summary},
        )
    )
    db.commit()
    return summary


@router.get("/plans")
def list_admin_plans(
    db: Session = Depends(get_db),
    _current_admin: UserDB = Depends(require_admin_user),
):
    """Return full plan catalog (active & inactive) with interval pricing history."""
    plans = list(
        db.scalars(
            select(PlanDB).order_by(PlanDB.price_cents.asc(), PlanDB.id.asc())
        ).all()
    )
    return {
        "plans": [_serialize_plan_for_admin(db, plan) for plan in plans],
    }


@router.post("/plans", status_code=status.HTTP_201_CREATED)
def create_admin_plan(
    payload: AdminCreatePlanRequest,
    db: Session = Depends(get_db),
    current_admin: UserDB = Depends(require_admin_user),
):
    """Create a new paid subscription plan and versioned interval pricing (audited)."""
    plan_id = payload.id.strip().lower()
    if not PLAN_ID_PATTERN.match(plan_id):
        raise HTTPException(
            status_code=400,
            detail="Plan ID must be 2–49 lowercase alphanumeric, hyphen, or underscore characters.",
        )
    if plan_id == "free":
        raise HTTPException(
            status_code=400,
            detail="Reserved 'free' plan cannot be recreated as a paid plan.",
        )
    try:
        currency = _validate_currency(payload.currency)
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from err

    if db.get(PlanDB, plan_id) is not None:
        raise HTTPException(
            status_code=409,
            detail=f"Plan '{plan_id}' already exists.",
        )
    clean_name = payload.name.strip()
    existing_name = db.scalar(
        select(PlanDB).where(func.lower(PlanDB.name) == clean_name.lower())
    )
    if existing_name is not None:
        raise HTTPException(
            status_code=409,
            detail=f"A plan named '{clean_name}' already exists.",
        )

    now = datetime.now(timezone.utc)
    plan = PlanDB(
        id=plan_id,
        name=clean_name,
        monthly_credits=payload.monthly_credit_release,
        price_cents=payload.monthly_amount_cents,
        is_active=payload.is_active,
        created_at=now,
    )
    db.add(plan)
    db.flush()

    _rotate_interval_price(
        db,
        plan_id=plan.id,
        billing_interval="monthly",
        amount_cents=payload.monthly_amount_cents,
        currency=currency,
        monthly_credit_release=payload.monthly_credit_release,
        now=now,
    )
    if payload.annual_amount_cents is not None:
        _rotate_interval_price(
            db,
            plan_id=plan.id,
            billing_interval="annual",
            amount_cents=payload.annual_amount_cents,
            currency=currency,
            monthly_credit_release=payload.monthly_credit_release,
            now=now,
        )

    db.add(
        AdminAuditLogDB(
            id=str(uuid4()),
            admin_user_id=current_admin.id,
            target_user_id=None,
            action="admin.billing.create_plan",
            reason=payload.reason.strip(),
            outcome="success",
            details={
                "plan_id": plan.id,
                "name": plan.name,
                "monthly_credit_release": payload.monthly_credit_release,
                "monthly_amount_cents": payload.monthly_amount_cents,
                "annual_amount_cents": payload.annual_amount_cents,
                "currency": currency,
                "is_active": payload.is_active,
            },
        )
    )
    db.commit()
    db.refresh(plan)
    return _serialize_plan_for_admin(db, plan)


@router.put("/plans/{plan_id}")
def update_admin_plan(
    plan_id: str,
    payload: AdminUpdatePlanRequest,
    db: Session = Depends(get_db),
    current_admin: UserDB = Depends(require_admin_user),
):
    """Update a plan's metadata, active status, or versioned interval pricing (audited)."""
    clean_plan_id = plan_id.strip().lower()
    plan = db.get(PlanDB, clean_plan_id)
    if plan is None:
        raise HTTPException(
            status_code=404,
            detail=f"Plan not found: {clean_plan_id}",
        )

    try:
        currency = _validate_currency(payload.currency)
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from err

    now = datetime.now(timezone.utc)
    if payload.name is not None:
        clean_name = payload.name.strip()
        duplicate = db.scalar(
            select(PlanDB).where(
                func.lower(PlanDB.name) == clean_name.lower(),
                PlanDB.id != plan.id,
            )
        )
        if duplicate is not None:
            raise HTTPException(
                status_code=409,
                detail=f"Another plan named '{clean_name}' already exists.",
            )
        plan.name = clean_name

    if payload.is_active is not None:
        plan.is_active = payload.is_active

    if plan.id == "free":
        if (
            payload.monthly_amount_cents is not None
            or payload.annual_amount_cents is not None
        ):
            raise HTTPException(
                status_code=400,
                detail="The Free plan cannot have paid interval prices.",
            )
        if payload.monthly_credit_release is not None:
            plan.monthly_credits = payload.monthly_credit_release
    else:
        current_monthly = db.scalar(
            select(PlanPriceDB).where(
                PlanPriceDB.plan_id == plan.id,
                PlanPriceDB.billing_interval == "monthly",
                PlanPriceDB.is_active.is_(True),
            )
        )
        current_annual = db.scalar(
            select(PlanPriceDB).where(
                PlanPriceDB.plan_id == plan.id,
                PlanPriceDB.billing_interval == "annual",
                PlanPriceDB.is_active.is_(True),
            )
        )

        target_release = (
            payload.monthly_credit_release
            if payload.monthly_credit_release is not None
            else (
                current_monthly.monthly_credit_release
                if current_monthly is not None
                else plan.monthly_credits
            )
        )
        if target_release <= 0:
            raise HTTPException(
                status_code=400,
                detail="Paid plans must grant a positive monthly credit release.",
            )

        target_monthly_cents = (
            payload.monthly_amount_cents
            if payload.monthly_amount_cents is not None
            else (
                current_monthly.amount_cents
                if current_monthly is not None
                else plan.price_cents
            )
        )
        if target_monthly_cents <= 0:
            raise HTTPException(
                status_code=400,
                detail="Paid plans must have a positive monthly price.",
            )

        plan.monthly_credits = target_release
        plan.price_cents = target_monthly_cents

        if (
            payload.monthly_amount_cents is not None
            or payload.monthly_credit_release is not None
            or current_monthly is None
        ):
            _rotate_interval_price(
                db,
                plan_id=plan.id,
                billing_interval="monthly",
                amount_cents=target_monthly_cents,
                currency=currency,
                monthly_credit_release=target_release,
                now=now,
            )

        if payload.disable_annual:
            if current_annual is not None:
                current_annual.is_active = False
                current_annual.updated_at = now
                db.flush()
        elif payload.annual_amount_cents is not None:
            _rotate_interval_price(
                db,
                plan_id=plan.id,
                billing_interval="annual",
                amount_cents=payload.annual_amount_cents,
                currency=currency,
                monthly_credit_release=target_release,
                now=now,
            )
        elif (
            current_annual is not None
            and payload.monthly_credit_release is not None
            and current_annual.monthly_credit_release != target_release
        ):
            # Keep annual monthly_credit_release strictly aligned with monthly (Billing v1.0)
            _rotate_interval_price(
                db,
                plan_id=plan.id,
                billing_interval="annual",
                amount_cents=current_annual.amount_cents,
                currency=current_annual.currency,
                monthly_credit_release=target_release,
                now=now,
            )

    db.add(
        AdminAuditLogDB(
            id=str(uuid4()),
            admin_user_id=current_admin.id,
            target_user_id=None,
            action="admin.billing.update_plan",
            reason=payload.reason.strip(),
            outcome="success",
            details={
                "plan_id": plan.id,
                "name": plan.name,
                "is_active": bool(plan.is_active),
                "monthly_credits": plan.monthly_credits,
                "price_cents": plan.price_cents,
                "annual_amount_cents": payload.annual_amount_cents,
                "disable_annual": payload.disable_annual,
            },
        )
    )
    db.commit()
    db.refresh(plan)
    return _serialize_plan_for_admin(db, plan)
