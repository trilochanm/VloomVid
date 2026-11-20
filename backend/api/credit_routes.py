from fastapi import APIRouter, Depends, Query, Response
from backend.api.schemas import CustomerCreditLedgerEntryResponse
from sqlalchemy.orm import Session

from backend.auth.dependencies import get_current_user
from backend.database.connection import get_db
from backend.database.models import UserDB
from backend.services.credit_service import (
    CreditService,
    MICROCREDITS_PER_CREDIT,
)


router = APIRouter(
    prefix="/api/v1/credits",
    tags=["credits"],
)


# ---------------------------------------------------------
# GET MY CREDIT BALANCE
# ---------------------------------------------------------

@router.get("/me")
def get_my_credit_balance(
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(
        get_current_user
    ),
):
    """
    Return the authenticated user's credit balance.
    """

    service = CreditService(db)

    balance_microcredits = service.get_balance(
        current_user.id
    )

    balance_credits = (
        balance_microcredits
        / MICROCREDITS_PER_CREDIT
    )

    return {
        "balance_microcredits": balance_microcredits,
        "balance_credits": balance_credits,
    }

# ---------------------------------------------------------
# GET MY CREDIT LEDGER
# ---------------------------------------------------------

@router.get(
    "/ledger",
    response_model=list[CustomerCreditLedgerEntryResponse],
)
def get_my_credit_ledger(
    response: Response,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    """
    Return sanitized customer credit ledger history for the authenticated user,
    ordered newest-first with validated pagination.
    """
    service = CreditService(db)
    entries = service.get_ledger_paginated(
        user_id=current_user.id,
        limit=limit,
        offset=offset,
    )
    total_count = service.count_ledger(user_id=current_user.id)
    response.headers["X-Total-Count"] = str(total_count)

    return [
        CustomerCreditLedgerEntryResponse(
            id=entry.id,
            amount_credits=entry.amount_microcredits / MICROCREDITS_PER_CREDIT,
            amount_microcredits=entry.amount_microcredits,
            entry_type=entry.entry_type,
            reference_id=entry.reference_id,
            description=entry.description,
            created_at=entry.created_at,
        )
        for entry in entries
    ]
