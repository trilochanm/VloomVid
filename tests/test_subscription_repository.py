from datetime import datetime, timedelta, timezone

from backend.database.connection import SessionLocal
from backend.database.models import (
    CreditLedgerEntryDB,
    UserCreditAccountDB,
    UserSubscriptionDB,
)
from backend.database.repository import SubscriptionRepository


TEST_USER_ID = "subscription_repository_test_user"
TEST_PLAN_ID = "free"
TEST_SUBSCRIPTION_ID = "subscription_repository_test_001"


def main():

    print()
    print("==============================")
    print("SUBSCRIPTION REPOSITORY TEST")
    print("==============================")

    db = SessionLocal()

    repository = SubscriptionRepository(db)

    try:

        # ---------------------------------
        # CLEANUP
        # ---------------------------------

        db.query(UserSubscriptionDB).filter(
            UserSubscriptionDB.id
            == TEST_SUBSCRIPTION_ID
        ).delete(
            synchronize_session=False
        )

        db.commit()

        # ---------------------------------
        # CREATE
        # ---------------------------------

        now = datetime.now(timezone.utc)

        period_end = now + timedelta(
            days=30
        )

        subscription = repository.create(
            subscription_id=TEST_SUBSCRIPTION_ID,
            user_id=TEST_USER_ID,
            plan_id=TEST_PLAN_ID,
            started_at=now,
            current_period_start=now,
            current_period_end=period_end,
        )

        assert subscription.id == (
            TEST_SUBSCRIPTION_ID
        )

        assert subscription.user_id == (
            TEST_USER_ID
        )

        assert subscription.plan_id == (
            TEST_PLAN_ID
        )

        assert subscription.status == "active"

        print(
            f"Created subscription: "
            f"{subscription.id}"
        )

        # ---------------------------------
        # GET BY ID
        # ---------------------------------

        retrieved = repository.get_by_id(
            TEST_SUBSCRIPTION_ID
        )

        assert retrieved is not None

        assert retrieved.id == (
            TEST_SUBSCRIPTION_ID
        )

        print(
            "Retrieved subscription by ID."
        )

        # ---------------------------------
        # GET ACTIVE FOR USER
        # ---------------------------------

        active = repository.get_active_for_user(
            TEST_USER_ID
        )

        assert active is not None

        assert active.id == (
            TEST_SUBSCRIPTION_ID
        )

        assert active.status == "active"

        print(
            "Active subscription lookup successful."
        )

        # ---------------------------------
        # CHANGE PLAN
        # ---------------------------------

        changed = repository.change_plan(
            subscription_id=TEST_SUBSCRIPTION_ID,
            plan_id="starter",
        )

        assert changed is not None

        assert changed.plan_id == "starter"

        print(
            "Subscription plan changed successfully."
        )

        # ---------------------------------
        # VERIFY ACTIVE AFTER PLAN CHANGE
        # ---------------------------------

        active = repository.get_active_for_user(
            TEST_USER_ID
        )

        assert active is not None
        assert active.plan_id == "starter"

        print(
            "Active subscription reflects new plan."
        )

        # ---------------------------------
        # CANCEL
        # ---------------------------------

        cancelled_at = datetime.now(
            timezone.utc
        )

        cancelled = repository.cancel(
            subscription_id=TEST_SUBSCRIPTION_ID,
            cancelled_at=cancelled_at,
        )

        assert cancelled is not None

        assert cancelled.status == "cancelled"

        assert cancelled.cancelled_at is not None

        print(
            "Subscription cancelled successfully."
        )

        # ---------------------------------
        # ACTIVE LOOKUP AFTER CANCELLATION
        # ---------------------------------

        active = repository.get_active_for_user(
            TEST_USER_ID
        )

        assert active is None

        print(
            "Cancelled subscription excluded "
            "from active lookup."
        )

        # ---------------------------------
        # GET CANCELLED SUBSCRIPTION
        # ---------------------------------

        retrieved = repository.get_by_id(
            TEST_SUBSCRIPTION_ID
        )

        assert retrieved is not None

        assert retrieved.status == "cancelled"

        print(
            "Cancelled subscription remains retrievable."
        )

        print()
        print("==============================")
        print(
            "SUBSCRIPTION REPOSITORY TEST SUCCESSFUL"
        )
        print("==============================")

    finally:

        db.query(UserSubscriptionDB).filter(
            UserSubscriptionDB.id
            == TEST_SUBSCRIPTION_ID
        ).delete(
            synchronize_session=False
        )

        db.commit()
        db.close()


if __name__ == "__main__":
    main()