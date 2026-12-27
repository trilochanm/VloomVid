"""FastAPI billing routes for Razorpay Checkout Orders and Webhooks."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.auth.dependencies import get_current_user
from backend.database.connection import get_db
from backend.database.models import UserDB
from backend.services.razorpay_service import (
    RazorpayBillingService,
    RazorpayConfigurationError,
    RazorpayProviderError,
    RazorpaySignatureError,
)


router = APIRouter(
    prefix="/api/v1/billing",
    tags=["billing"],
)


class CreateRazorpayOrderRequest(BaseModel):
    plan_id: str = Field(..., min_length=1, max_length=100)
    billing_interval: Literal["monthly", "annual"] = "monthly"
    currency: Literal["USD", "INR"] = "USD"


class VerifyRazorpayPaymentRequest(BaseModel):
    razorpay_order_id: str = Field(..., min_length=1, max_length=120)
    razorpay_payment_id: str = Field(..., min_length=1, max_length=120)
    razorpay_signature: str = Field(..., min_length=1, max_length=256)


@router.get("/summary")
def get_billing_summary(
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    """Return active/latest subscription summary and billing configuration."""
    service = RazorpayBillingService(db)
    return service.get_user_billing_summary(current_user.id)


@router.get("/orders")
def get_billing_orders(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    """Return paginated customer-safe payment order history for the current user."""
    service = RazorpayBillingService(db)
    return service.list_user_orders(
        current_user.id,
        limit=limit,
        offset=offset,
    )


@router.get("/currencies")
def get_billing_currencies(db: Session = Depends(get_db)):
    """Return supported checkout currencies (USD, INR) and server conversion rate."""
    service = RazorpayBillingService(db)
    return service.get_currency_options()


@router.get("/razorpay/config")
def get_razorpay_config(db: Session = Depends(get_db)):
    """Return safe public Razorpay checkout configuration (never exposes secret)."""
    service = RazorpayBillingService(db)
    return service.get_public_config()


@router.post("/razorpay/orders")
def create_razorpay_order(
    payload: CreateRazorpayOrderRequest,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    """Create a server-priced Razorpay checkout order for a paid plan."""
    service = RazorpayBillingService(db)
    try:
        return service.create_checkout_order(
            user=current_user,
            plan_id=payload.plan_id,
            billing_interval=payload.billing_interval,
            currency=payload.currency,
        )
    except RazorpayConfigurationError as err:
        raise HTTPException(
            status_code=503,
            detail={"code": "razorpay_not_configured", "message": str(err)},
        ) from err
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from err
    except RazorpayProviderError as err:
        raise HTTPException(status_code=502, detail=str(err)) from err


@router.post("/razorpay/verify")
def verify_razorpay_payment(
    payload: VerifyRazorpayPaymentRequest,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    """Verify Razorpay Checkout HMAC signature and activate subscription atomically."""
    service = RazorpayBillingService(db)
    try:
        return service.verify_and_fulfill_payment(
            user=current_user,
            razorpay_order_id=payload.razorpay_order_id,
            razorpay_payment_id=payload.razorpay_payment_id,
            razorpay_signature=payload.razorpay_signature,
        )
    except RazorpayConfigurationError as err:
        raise HTTPException(
            status_code=503,
            detail={"code": "razorpay_not_configured", "message": str(err)},
        ) from err
    except RazorpaySignatureError as err:
        raise HTTPException(status_code=400, detail=str(err)) from err
    except ValueError as err:
        raise HTTPException(status_code=404, detail=str(err)) from err


@router.post("/razorpay/webhook")
async def razorpay_webhook(
    request: Request,
    x_razorpay_signature: str | None = Header(default=None, alias="X-Razorpay-Signature"),
    x_razorpay_event_id: str | None = Header(default=None, alias="X-Razorpay-Event-Id"),
    db: Session = Depends(get_db),
):
    """Process signed Razorpay webhook deliveries idempotently."""
    raw_body = await request.body()
    service = RazorpayBillingService(db)
    try:
        return service.process_webhook(
            raw_body=raw_body,
            signature_header=x_razorpay_signature,
            event_id_header=x_razorpay_event_id,
        )
    except RazorpayConfigurationError as err:
        raise HTTPException(
            status_code=503,
            detail={"code": "razorpay_webhook_not_configured", "message": str(err)},
        ) from err
    except RazorpaySignatureError as err:
        raise HTTPException(status_code=400, detail=str(err)) from err
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from err
