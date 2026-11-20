from decimal import Decimal

from backend.database.connection import SessionLocal
from backend.services.credit_service import CreditService


TEST_USER_ID = "credit_service_test_user"


def main():

    print()
    print("==============================")
    print("CREDIT SERVICE TEST")
    print("==============================")

    db = SessionLocal()

    try:

        service = CreditService(db)

        # ---------------------------------
        # CLEANUP
        # ---------------------------------

        from backend.database.models import (
            CreditLedgerEntryDB,
            UserCreditAccountDB,
        )

        db.query(CreditLedgerEntryDB).filter(
            CreditLedgerEntryDB.user_id == TEST_USER_ID
        ).delete(
            synchronize_session=False
        )

        db.query(UserCreditAccountDB).filter(
            UserCreditAccountDB.user_id == TEST_USER_ID
        ).delete(
            synchronize_session=False
        )

        db.commit()

        # ---------------------------------
        # DOLLARS → MICROCREDITS
        # ---------------------------------

        assert (
            service.dollars_to_microcredits(
                Decimal("0.50")
            )
            == 5000
        )

        assert (
            service.dollars_to_microcredits(
                Decimal("1.40")
            )
            == 14000
        )

        assert (
            service.dollars_to_microcredits(
                Decimal("4.00")
            )
            == 40000
        )

        assert (
            service.dollars_to_microcredits(
                Decimal("0.0428")
            )
            == 428
        )

        print(
            "Dollar → microcredit conversion successful."
        )

        # ---------------------------------
        # ZERO
        # ---------------------------------

        assert (
            service.dollars_to_microcredits(
                Decimal("0")
            )
            == 0
        )

        print(
            "Zero-value conversion successful."
        )

        # ---------------------------------
        # GRANT CREDITS
        # ---------------------------------

        service.grant_credits(
            user_id=TEST_USER_ID,
            amount_microcredits=10000,
            entry_type="subscription",
            reference_id="subscription_test_001",
            description="Test subscription",
        )

        balance = service.get_balance(
            TEST_USER_ID
        )

        assert balance == 10000

        print(
            "Credit grant successful."
        )

        # ---------------------------------
        # CHARGE CREDITS
        # ---------------------------------

        service.charge_credits(
            user_id=TEST_USER_ID,
            amount_microcredits=2500,
            reference_id="video_test_001",
            description="Test generation",
        )

        balance = service.get_balance(
            TEST_USER_ID
        )

        assert balance == 7500

        print(
            "Credit charge successful."
        )

        # ---------------------------------
        # REFUND
        # ---------------------------------

        service.refund_credits(
            user_id=TEST_USER_ID,
            amount_microcredits=2500,
            reference_id="video_test_001",
            description="Failed generation refund",
        )

        balance = service.get_balance(
            TEST_USER_ID
        )

        assert balance == 10000

        print(
            "Credit refund successful."
        )

        # ---------------------------------
        # NEGATIVE VALUE
        # ---------------------------------

        try:

            service.grant_credits(
                user_id=TEST_USER_ID,
                amount_microcredits=-100,
                entry_type="bonus",
            )

            raise AssertionError(
                "Negative grant should fail."
            )

        except ValueError:
            print(
                "Negative grant rejected. OK"
            )

        # ---------------------------------
        # LEDGER
        # ---------------------------------

        ledger = service.repository.get_ledger(
            TEST_USER_ID
        )

        assert len(ledger) == 3

        total = sum(
            entry.amount_microcredits
            for entry in ledger
        )

        assert total == 10000

        print(
            "Ledger reconciliation successful."
        )

        print()
        print("==============================")
        print(
            "CREDIT SERVICE TEST SUCCESSFUL"
        )
        print("==============================")

    finally:

        db.query(CreditLedgerEntryDB).filter(
            CreditLedgerEntryDB.user_id == TEST_USER_ID
        ).delete(
            synchronize_session=False
        )

        db.query(UserCreditAccountDB).filter(
            UserCreditAccountDB.user_id == TEST_USER_ID
        ).delete(
            synchronize_session=False
        )

        db.commit()
        db.close()


if __name__ == "__main__":
    main()