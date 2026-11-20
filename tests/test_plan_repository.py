from backend.database.connection import (
    SessionLocal,
    init_db,
)

from backend.database.repository import (
    PlanRepository,
)


def main():

    print()
    print("==============================")
    print("PLAN REPOSITORY TEST")
    print("==============================")

    init_db()

    db = SessionLocal()

    repository = PlanRepository(db)

    plan_id = "plan_repository_test_001"

    try:

        # ---------------------------------
        # CLEAN UP PREVIOUS TEST RECORD
        # ---------------------------------

        existing = repository.get_by_id(
            plan_id
        )

        if existing is not None:
            repository.delete(plan_id)

        # ---------------------------------
        # CREATE
        # ---------------------------------

        plan = repository.create(
            plan_id=plan_id,
            name="Repository Test Plan",
            monthly_credits=1000,
            price_cents=999,
        )

        print(
            f"Created plan: {plan.id}"
        )

        assert plan.id == plan_id
        assert plan.name == "Repository Test Plan"
        assert plan.monthly_credits == 1000
        assert plan.price_cents == 999
        assert plan.is_active is True

        # ---------------------------------
        # GET BY ID    
        # ---------------------------------

        retrieved = repository.get_by_id(
            plan_id
        )

        assert retrieved is not None
        assert retrieved.id == plan_id

        print(
            f"Retrieved plan: {retrieved.id}"
        )

        # ---------------------------------
        # GET BY NAME
        # ---------------------------------

        retrieved_by_name = repository.get_by_name(
            "Repository Test Plan"
        )

        assert retrieved_by_name is not None
        assert retrieved_by_name.id == plan_id

        print(
            "Retrieved plan by name."
        )

        # ---------------------------------
        # ACTIVE PLANS
        # ---------------------------------

        active_plans = repository.get_active_plans()

        assert any(
            item.id == plan_id
            for item in active_plans
        )

        print(
            "Active plan lookup successful."
        )

        # ---------------------------------
        # UPDATE
        # ---------------------------------

        updated = repository.update(
            plan_id,
            monthly_credits=2000,
            price_cents=1499,
        )

        assert updated is not None
        assert updated.monthly_credits == 2000
        assert updated.price_cents  == 1499

        print(
            "Plan updated successfully."
        )

        # ---------------------------------
        # DEACTIVATE
        # ---------------------------------

        deactivated = repository.update(
            plan_id,
            is_active=False,
        )

        assert deactivated is not None
        assert deactivated.is_active is False

        print(
            "Plan deactivated."
        )

        # ---------------------------------
        # VERIFY NOT IN ACTIVE PLANS
        # ---------------------------------

        active_plans = repository.get_active_plans()

        assert not any(
            item.id == plan_id
            for item in active_plans
        )

        print(
            "Inactive plan excluded from active list."
        )

        # ---------------------------------
        # DELETE
        # ---------------------------------

        deleted = repository.delete(
            plan_id
        )

        assert deleted is True

        assert repository.get_by_id(
            plan_id
        ) is None

        print(
            "Test plan deleted."
        )

        print()
        print("==============================")
        print("PLAN REPOSITORY TEST SUCCESSFUL")
        print("==============================")

    finally:

        # Safety cleanup
        existing = repository.get_by_id(
            plan_id
        )

        if existing is not None:
            repository.delete(plan_id)

        db.close()


if __name__ == "__main__":
    main()