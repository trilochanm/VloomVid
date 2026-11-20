from backend.database.connection import (
    SessionLocal,
    init_db,
)

from backend.database.repository import (
    ModelPricingRepository,
)


def main():

    print()
    print("==============================")
    print("MODEL PRICING REPOSITORY TEST")
    print("==============================")

    init_db()

    db = SessionLocal()

    repository = ModelPricingRepository(db)

    pricing_id = "pricing_repository_test_001"

    try:

        # ---------------------------------
        # CLEANUP PREVIOUS TEST RECORD
        # ---------------------------------

        existing = repository.get_by_id(
            pricing_id
        )

        if existing is not None:
            repository.delete(pricing_id)

        # ---------------------------------
        # CREATE
        # ---------------------------------

        pricing = repository.create(
            pricing_id=pricing_id,
            provider="test-provider",
            model="test-video-model",
            input_type="text",
            output_type="video",
            billing_unit="second",
            billing_quantity=1,
            price_usd_micros=50000,
        )

        print(
            f"Created pricing: {pricing.id}"
        )

        assert pricing.id == pricing_id
        assert pricing.provider == "test-provider"
        assert pricing.model == "test-video-model"
        assert pricing.input_type == "text"
        assert pricing.output_type == "video"
        assert pricing.billing_unit == "second"
        assert pricing.billing_quantity == 1
        assert pricing.price_usd_micros == 50000
        assert pricing.is_active is True

        # ---------------------------------
        # GET BY ID
        # ---------------------------------

        retrieved = repository.get_by_id(
            pricing_id
        )

        assert retrieved is not None
        assert retrieved.id == pricing_id

        print(
            f"Retrieved pricing: {retrieved.id}"
        )

        # ---------------------------------
        # GET BY PROVIDER + MODEL
        # ---------------------------------

        retrieved_by_model = (
            repository.get_by_provider_model(
                provider="test-provider",
                model="test-video-model",
            )
        )

        assert retrieved_by_model is not None
        assert (
            retrieved_by_model.id
            == pricing_id
        )

        print(
            "Retrieved pricing by provider/model."
        )

        # ---------------------------------
        # ACTIVE PRICING
        # ---------------------------------

        active_pricing = (
            repository.get_active_pricing()
        )

        assert any(
            item.id == pricing_id
            for item in active_pricing
        )

        print(
            "Active pricing lookup successful."
        )

        # ---------------------------------
        # UPDATE PRICE
        # ---------------------------------

        updated = repository.update(
            pricing_id,
            price_usd_micros=70000,
        )

        assert updated is not None
        assert (
            updated.price_usd_micros
            == 70000
        )

        print(
            "Pricing updated successfully."
        )

        # ---------------------------------
        # DEACTIVATE
        # ---------------------------------

        deactivated = repository.update(
            pricing_id,
            is_active=False,
        )

        assert deactivated is not None
        assert deactivated.is_active is False

        print(
            "Pricing deactivated."
        )

        # ---------------------------------
        # ACTIVE LOOKUP MUST EXCLUDE IT
        # ---------------------------------

        active_pricing = (
            repository.get_active_pricing()
        )

        assert not any(
            item.id == pricing_id
            for item in active_pricing
        )

        result = repository.get_by_provider_model(
            provider="test-provider",
            model="test-video-model",
        )

        assert result is None

        print(
            "Inactive pricing excluded correctly."
        )

        # ---------------------------------
        # DELETE
        # ---------------------------------

        deleted = repository.delete(
            pricing_id
        )

        assert deleted is True

        assert (
            repository.get_by_id(pricing_id)
            is None
        )

        print(
            "Test pricing deleted."
        )

        print()
        print("==============================")
        print(
            "MODEL PRICING REPOSITORY "
            "TEST SUCCESSFUL"
        )
        print("==============================")

    finally:

        # Safety cleanup
        existing = repository.get_by_id(
            pricing_id
        )

        if existing is not None:
            repository.delete(pricing_id)

        db.close()


if __name__ == "__main__":
    main()