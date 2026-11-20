from backend.database.connection import (
    SessionLocal,
    init_db,
)

from backend.database.repository import (
    CreditRepository,
)


TEST_USER_ID = "credit_repository_test_user"


def main():

    print()
    print("==============================")
    print("CREDIT REPOSITORY TEST")
    print("==============================")

    init_db()

    db = SessionLocal()

    repository = CreditRepository(db)

    try:

        # Direct cleanup for this isolated test user.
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
        # CREATE ACCOUNT
        # ---------------------------------

        account = repository.create_account(
            TEST_USER_ID
        )

        assert account.user_id == TEST_USER_ID
        assert account.balance_microcredits == 0

        print("Credit account created.")

        # ---------------------------------
        # INITIAL BALANCE
        # ---------------------------------

        balance = repository.get_balance(
            TEST_USER_ID
        )

        assert balance == 0

        print(
            "Initial balance: 0 microcredits."
        )

        # ---------------------------------
        # ADD CREDITS
        # ---------------------------------

        repository.add_credits(
            user_id=TEST_USER_ID,
            amount_microcredits=10000,
            entry_type="subscription",
            reference_id="subscription_test_001",
            description="Test subscription credits",
        )

        balance = repository.get_balance(
            TEST_USER_ID
        )

        assert balance == 10000

        print(
            "Added 10,000 microcredits."
        )

        # ---------------------------------
        # SECOND CREDIT ADDITION
        # ---------------------------------

        repository.add_credits(
            user_id=TEST_USER_ID,
            amount_microcredits=5000,
            entry_type="bonus",
            reference_id="bonus_test_001",
            description="Test bonus credits",
        )

        balance = repository.get_balance(
            TEST_USER_ID
        )

        assert balance == 15000

        print(
            "Added 5,000 bonus microcredits."
        )

        # ---------------------------------
        # DEDUCT CREDITS
        # ---------------------------------

        entry = repository.deduct_credits(
            user_id=TEST_USER_ID,
            amount_microcredits=4000,
            entry_type="generation",
            reference_id="video_test_001",
            description="Test video generation",
        )

        assert entry.amount_microcredits == -4000

        balance = repository.get_balance(
            TEST_USER_ID
        )

        assert balance == 11000

        print(
            "Deducted 4,000 microcredits."
        )

        # ---------------------------------
        # SECOND DEDUCTION
        # ---------------------------------

        repository.deduct_credits(
            user_id=TEST_USER_ID,
            amount_microcredits=1000,
            entry_type="generation",
            reference_id="video_test_002",
            description="Second test generation",
        )

        balance = repository.get_balance(
            TEST_USER_ID
        )

        assert balance == 10000

        print(
            "Second deduction successful."
        )

        # ---------------------------------
        # INSUFFICIENT CREDITS
        # ---------------------------------

        try:

            repository.deduct_credits(
                user_id=TEST_USER_ID,
                amount_microcredits=20000,
                entry_type="generation",
                reference_id="video_test_003",
            )

            raise AssertionError(
                "Insufficient credits should fail."
            )

        except ValueError as error:

            assert str(error) == (
                "Insufficient credits."
            )

            print(
                "Insufficient credits rejected. OK"
            )

        # ---------------------------------
        # BALANCE MUST NOT GO NEGATIVE
        # ---------------------------------

        balance = repository.get_balance(
            TEST_USER_ID
        )

        assert balance == 10000
        assert balance >= 0

        print(
            "Balance protected from negative value. OK"
        )

        # ---------------------------------
        # LEDGER
        # ---------------------------------

        ledger = repository.get_ledger(
            TEST_USER_ID
        )

        assert len(ledger) == 4

        total = sum(
            entry.amount_microcredits
            for entry in ledger
        )

        assert total == 10000

        print(
            f"Ledger entries: {len(ledger)}"
        )

        print(
            "Ledger balance reconciliation successful."
        )

        # ---------------------------------
        # VERIFY ENTRY TYPES
        # ---------------------------------

        entry_types = {
            entry.entry_type
            for entry in ledger
        }

        assert "subscription" in entry_types
        assert "bonus" in entry_types
        assert "generation" in entry_types

        print(
            "Ledger entry types verified."
        )

        print()
        print("==============================")
        print(
            "CREDIT REPOSITORY TEST SUCCESSFUL"
        )
        print("==============================")

    finally:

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
        db.close()


if __name__ == "__main__":
    main()