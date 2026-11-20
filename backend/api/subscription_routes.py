from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.auth.dependencies import get_current_user
from backend.database.connection import get_db
from backend.database.models import UserDB
from backend.services.subscription_service import (
    PaidSubscriptionCheckoutUnavailableError,
    SubscriptionService,
)


router = APIRouter(
    prefix="/api/v1/subscriptions",
    tags=["subscriptions"],
)


# ---------------------------------------------------------
# CREATE SUBSCRIPTION
# ---------------------------------------------------------

@router.post("")
def create_subscription(
    plan_id: str,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(
        get_current_user
    ),
):
    """
    Create a subscription for the authenticated user.
    """

    service = SubscriptionService(db)

    try:

        subscription = (
            service.create_subscription(
                user_id=current_user.id,
                plan_id=plan_id,
            )
        )

    except PaidSubscriptionCheckoutUnavailableError as error:

        raise HTTPException(
            status_code=503,
            detail={
                "code": "paid_checkout_unavailable",
                "message": str(error),
            },
        ) from error

    except ValueError as error:

        raise HTTPException(
            status_code=400,
            detail=str(error),
        ) from error

    return {
        "subscription_id": subscription.id,
        "user_id": subscription.user_id,
        "plan_id": subscription.plan_id,
        "status": subscription.status,
        "current_period_start": (
            subscription.current_period_start
        ),
        "current_period_end": (
            subscription.current_period_end
        ),
    }


# ---------------------------------------------------------
# GET MY SUBSCRIPTION
# ---------------------------------------------------------

@router.get("/me")
def get_my_subscription(
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(
        get_current_user
    ),
):
    """
    Return the authenticated user's active subscription.
    """

    service = SubscriptionService(db)

    subscription = (
        service.get_active_subscription(
            current_user.id
        )
    )

    if subscription is None:

        raise HTTPException(
            status_code=404,
            detail="No active subscription found.",
        )

    return {
        "subscription_id": subscription.id,
        "user_id": subscription.user_id,
        "plan_id": subscription.plan_id,
        "status": subscription.status,
        "current_period_start": (
            subscription.current_period_start
        ),
        "current_period_end": (
            subscription.current_period_end
        ),
    }


# ---------------------------------------------------------
# CANCEL SUBSCRIPTION
# ---------------------------------------------------------

@router.post("/{subscription_id}/cancel")
def cancel_subscription(
    subscription_id: str,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(
        get_current_user
    ),
):
    """
    Cancel the authenticated user's subscription.
    """

    service = SubscriptionService(db)

    subscription = (
        service.subscription_repository
        .get_by_id(subscription_id)
    )

    if subscription is None:
        raise HTTPException(
            status_code=404,
            detail="Subscription not found.",
        )

    # ---------------------------------------------
    # OWNERSHIP CHECK
    # ---------------------------------------------

    if subscription.user_id != current_user.id:

        raise HTTPException(
            status_code=404,
            detail="Subscription not found.",
        )

    try:

        cancelled = (
            service.cancel_subscription(
                subscription_id
            )
        )

    except ValueError as error:

        raise HTTPException(
            status_code=400,
            detail=str(error),
        ) from error

    return {
        "subscription_id": cancelled.id,
        "status": cancelled.status,
        "cancelled_at": cancelled.cancelled_at,
    }