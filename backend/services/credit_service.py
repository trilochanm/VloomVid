from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy.orm import Session

from backend.database.repository import CreditRepository


MICROCREDITS_PER_CREDIT = 100
DOLLARS_PER_CREDIT = Decimal("0.01")


class CreditService:
    """
    Business logic for user credits.

    1 credit = $0.01 of customer-equivalent value.
    1 credit = 100 microcredits.
    """

    def __init__(self, db: Session):
        self.repository = CreditRepository(db)

    # ---------------------------------------------------------
    # CREDIT CONVERSION
    # ---------------------------------------------------------

    @staticmethod
    def dollars_to_microcredits(
        dollar_value: Decimal,
    ) -> int:
        """
        Convert customer-equivalent dollar value
        into integer microcredits.
        """

        if dollar_value < 0:
            raise ValueError(
                "Dollar value cannot be negative."
            )

        credits = (
            dollar_value
            / DOLLARS_PER_CREDIT
        )

        microcredits = (
            credits
            * MICROCREDITS_PER_CREDIT
        )

        return int(
            microcredits.quantize(
                Decimal("1"),
                rounding=ROUND_HALF_UP,
            )
        )

    # ---------------------------------------------------------
    # ACCOUNT
    # ---------------------------------------------------------

    def get_balance(
        self,
        user_id: str,
    ) -> int:

        return self.repository.get_balance(
            user_id
        )

    # ---------------------------------------------------------
    # GRANT CREDITS
    # ---------------------------------------------------------

    def grant_credits(
        self,
        user_id: str,
        amount_microcredits: int,
        entry_type: str,
        reference_id: str | None = None,
        description: str | None = None,
    ):

        if amount_microcredits <= 0:
            raise ValueError(
                "Credit amount must be greater than zero."
            )

        return self.repository.add_credits(
            user_id=user_id,
            amount_microcredits=amount_microcredits,
            entry_type=entry_type,
            reference_id=reference_id,
            description=description,
        )

    # ---------------------------------------------------------
    # CHARGE CREDITS
    # ---------------------------------------------------------

    def charge_credits(
        self,
        user_id: str,
        amount_microcredits: int,
        reference_id: str,
        description: str | None = None,
    ):

        if amount_microcredits <= 0:
            raise ValueError(
                "Credit amount must be greater than zero."
            )

        return self.repository.deduct_credits(
            user_id=user_id,
            amount_microcredits=amount_microcredits,
            entry_type="generation",
            reference_id=reference_id,
            description=description,
        )

    # ---------------------------------------------------------
    # REFUND CREDITS
    # ---------------------------------------------------------

    def refund_credits(
        self,
        user_id: str,
        amount_microcredits: int,
        reference_id: str,
        description: str | None = None,
    ):

        if amount_microcredits <= 0:
            raise ValueError(
                "Credit amount must be greater than zero."
            )

        return self.repository.add_credits(
            user_id=user_id,
            amount_microcredits=amount_microcredits,
            entry_type="refund",
            reference_id=reference_id,
            description=description,
        )

    def refund_failed_generation(
        self,
        job_id: str,
    ):
        return self.repository.refund_failed_generation(
            job_id=job_id,
        )

    def get_ledger_paginated(
        self,
        user_id: str,
        limit: int = 20,
        offset: int = 0,
    ):
        return self.repository.get_ledger_paginated(
            user_id=user_id,
            limit=limit,
            offset=offset,
        )

    def count_ledger(
        self,
        user_id: str,
    ) -> int:
        return self.repository.count_ledger_for_user(
            user_id=user_id,
        )
