from unittest.mock import patch

from backend.database.connection import SessionLocal
from backend.database.models import (
    CreditLedgerEntryDB,
    UserCreditAccountDB,
    UserSubscriptionDB,
)
from backend.services.subscription_service import (
    SubscriptionService,
)


TEST_USER_ID = "subscription_transaction_test_user"
TEST_PLAN_ID = "starter"


def main():

    print()
    print("==============================")
    print("SUBSCRIPTION TRANSACTION TEST")
    print("==============================")

    db = SessionLocal()

    try:

        service = SubscriptionService(db)

        # ---------------------------------
        # CLEANUP
        # ---------------------------------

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

        db.query(UserSubscriptionDB).filter(
            UserSubscriptionDB.user_id == TEST_USER_ID
        ).delete(
            synchronize_session=False
        )

        db.commit()

        # ---------------------------------
        # FORCE CREDIT FAILURE
        # ---------------------------------

        with patch.object(
            service.credit_repository,
            "add_credits",
            side_effect=RuntimeError(
                "Simulated credit failure"
            ),
        ):

            try:

                service.create_subscription(
                    user_id=TEST_USER_ID,
                    plan_id=TEST_PLAN_ID,
                )

                raise AssertionError(
                    "Subscription creation should fail."
                )

            except RuntimeError as error:

                assert str(error) == (
                    "Simulated credit failure"
                )

                print(
                    "Credit failure simulated. OK"
                )

        # ---------------------------------
        # VERIFY SUBSCRIPTION ROLLED BACK
        # ---------------------------------

        subscription = (
            db.query(UserSubscriptionDB)
            .filter(
                UserSubscriptionDB.user_id
                == TEST_USER_ID
            )
            .first()
        )

        assert subscription is None

        print(
            "Subscription rollback verified. OK"
        )

        # ---------------------------------
        # VERIFY CREDIT ACCOUNT ROLLED BACK
        # ---------------------------------

        account = (
            db.query(UserCreditAccountDB)
            .filter(
                UserCreditAccountDB.user_id
                == TEST_USER_ID
            )
            .first()
        )

        assert account is None

        print(
            "Credit account rollback verified. OK"
        )

        # ---------------------------------
        # VERIFY LEDGER ROLLED BACK
        # ---------------------------------

        ledger = (
            db.query(CreditLedgerEntryDB)
            .filter(
                CreditLedgerEntryDB.user_id
                == TEST_USER_ID
            )
            .all()
        )

        assert len(ledger) == 0

        print(
            "Credit ledger rollback verified. OK"
        )

        print()
        print("==============================")
        print(
            "SUBSCRIPTION TRANSACTION TEST SUCCESSFUL"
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

        db.query(UserSubscriptionDB).filter(
            UserSubscriptionDB.user_id == TEST_USER_ID
        ).delete(
            synchronize_session=False
        )

        db.commit()
        db.close()


if __name__ == "__main__":
    main()