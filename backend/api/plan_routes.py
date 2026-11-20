from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.api.schemas import CustomerPlanResponse
from backend.database.connection import get_db
from backend.database.repository import PlanRepository
from backend.services.subscription_service import resolve_plan_concurrency_limit


router = APIRouter(
    prefix="/api/v1/plans",
    tags=["plans"],
)


@router.get(
    "",
    response_model=list[CustomerPlanResponse],
)
def list_active_plans(
    db: Session = Depends(get_db),
):
    """
    Return active subscription plans with customer-safe fields only.
    """
    repository = PlanRepository(db)
    plans = repository.get_active_plans()

    return [
        CustomerPlanResponse(
            id=plan.id,
            name=plan.name,
            monthly_credits=plan.monthly_credits,
            price_cents=plan.price_cents,
            price_usd=round(plan.price_cents / 100.0, 2),
            concurrency_limit=resolve_plan_concurrency_limit(plan),
            prices=[
                {
                    "billing_interval": price.billing_interval,
                    "amount_cents": price.amount_cents,
                    "currency": price.currency,
                    "monthly_credit_release": (
                        price.monthly_credit_release
                    ),
                }
                for price in repository.get_prices_for_plan(plan.id)
            ],
        )
        for plan in plans
    ]
