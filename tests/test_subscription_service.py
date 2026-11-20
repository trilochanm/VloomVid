from backend.database.connection import SessionLocal
from backend.database.models import (
    CreditLedgerEntryDB,
    UserCreditAccountDB,
    UserSubscriptionDB,
)
from backend.services.subscription_service import (
    SubscriptionService,
)


TEST_USER_ID = "subscription_service_test_user"
TEST_PLAN_ID = "starter"
TEST_SUBSCRIPTION_ID = None


def main():

    print()
    print("==============================")
    print("SUBSCRIPTION SERVICE TEST")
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
        # CREATE STARTER SUBSCRIPTION
        # ---------------------------------

        subscription = service.create_subscription(
            user_id=TEST_USER_ID,
            plan_id=TEST_PLAN_ID,
        )

        global TEST_SUBSCRIPTION_ID
        TEST_SUBSCRIPTION_ID = subscription.id

        assert subscription.user_id == TEST_USER_ID
        assert subscription.plan_id == TEST_PLAN_ID
        assert subscription.status == "active"

        print(
            f"Created subscription: "
            f"{subscription.id}"
        )

        # ---------------------------------
        # VERIFY PERIOD
        # ---------------------------------

        assert (
            subscription.current_period_start
            is not None
        )

        assert (
            subscription.current_period_end
            is not None
        )

        assert (
            subscription.current_period_end
            > subscription.current_period_start
        )

        print(
            "Subscription period created successfully."
        )

        # ---------------------------------
        # VERIFY CREDIT ACCOUNT
        # ---------------------------------

        balance = service.credit_repository.get_balance(
            TEST_USER_ID
        )

        # Starter = 900 credits
        # 1 credit = 100 microcredits
        expected_balance = 900 * 100

        assert balance == expected_balance

        print(
            f"Monthly credits granted: "
            f"{balance} microcredits."
        )

        # ---------------------------------
        # VERIFY LEDGER
        # ---------------------------------

        ledger = (
            service.credit_repository
            .get_ledger(TEST_USER_ID)
        )

        assert len(ledger) == 1

        entry = ledger[0]

        assert entry.amount_microcredits == (
            expected_balance
        )

        assert entry.entry_type == "subscription"

        assert entry.reference_id == (
            subscription.id
        )

        print(
            "Subscription credit ledger entry verified."
        )

        # ---------------------------------
        # ACTIVE SUBSCRIPTION LOOKUP
        # ---------------------------------

        active = (
            service.get_active_subscription(
                TEST_USER_ID
            )
        )

        assert active is not None
        assert active.id == subscription.id

        print(
            "Active subscription lookup successful."
        )

        # ---------------------------------
        # DUPLICATE SUBSCRIPTION
        # ---------------------------------

        try:

            service.create_subscription(
                user_id=TEST_USER_ID,
                plan_id="creator",
            )

            raise AssertionError(
                "Duplicate active subscription "
                "should be rejected."
            )

        except ValueError as error:

            assert str(error) == (
                "User already has an active subscription."
            )

            print(
                "Duplicate active subscription rejected. OK"
            )

        # ---------------------------------
        # CANCEL
        # ---------------------------------

        cancelled = (
            service.cancel_subscription(
                subscription.id
            )
        )

        assert cancelled is not None
        assert cancelled.status == "cancelled"
        assert cancelled.cancelled_at is not None

        print(
            "Subscription cancellation successful."
        )

        # ---------------------------------
        # ACTIVE LOOKUP AFTER CANCEL
        # ---------------------------------

        active = (
            service.get_active_subscription(
                TEST_USER_ID
            )
        )

        assert active is None

        print(
            "Cancelled subscription excluded "
            "from active lookup."
        )

        # ---------------------------------
        # BALANCE REMAINS
        # ---------------------------------

        balance = service.credit_repository.get_balance(
            TEST_USER_ID
        )

        assert balance == expected_balance

        print(
            "Existing credits preserved after cancellation."
        )

        print()
        print("==============================")
        print(
            "SUBSCRIPTION SERVICE TEST SUCCESSFUL"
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