from decimal import Decimal

from uuid import uuid4

import pytest
from pydantic import ValidationError

from backend.config import Settings, settings
from backend.database.connection import SessionLocal
from backend.database.models import ModelPricingDB
from backend.services.pricing_service import PricingService


def assert_decimal(actual, expected):
    assert actual == Decimal(expected), (
        f"Expected {expected}, got {actual}"
    )


def main():

    print()
    print("==============================")
    print("PRICING SERVICE TEST")
    print("==============================")

    db = SessionLocal()

    try:

        service = PricingService(db)

        # ---------------------------------
        # WAN 2.5 — 1 SECOND
        # ---------------------------------

        cost = service.calculate_provider_cost(
            provider="fal",
            model="fal-ai/wan-25-preview/text-to-video",
            usage_quantity=1,
            pricing_parameters={"resolution": "480p"},
        )

        assert_decimal(
            cost,
            "0.050000",
        )

        value = service.calculate_customer_value(
            provider="fal",
            model="fal-ai/wan-25-preview/text-to-video",
            usage_quantity=1,
            pricing_parameters={"resolution": "480p"},
        )

        assert_decimal(
            value,
            "0.100000",
        )

        print(
            "Wan 2.5 — 1 second: "
            "$0.05 cost -> $0.10 value."
        )

        # ---------------------------------
        # WAN 2.5 — 5 SECONDS
        # ---------------------------------

        cost = service.calculate_provider_cost(
            provider="fal",
            model="fal-ai/wan-25-preview/text-to-video",
            usage_quantity=5,
            pricing_parameters={"resolution": "480p"},
        )

        assert_decimal(
            cost,
            "0.250000",
        )

        value = service.calculate_customer_value(
            provider="fal",
            model="fal-ai/wan-25-preview/text-to-video",
            usage_quantity=5,
            pricing_parameters={"resolution": "480p"},
        )

        assert_decimal(
            value,
            "0.500000",
        )

        print(
            "Wan 2.5 — 5 seconds: "
            "$0.25 cost -> $0.50 value."
        )

        # ---------------------------------
        # KLING — 10 SECONDS
        # ---------------------------------

        cost = service.calculate_provider_cost(
            provider="fal",
            model="fal-ai/kling-video/v2.5-turbo/pro/image-to-video",
            usage_quantity=10,
        )

        assert_decimal(
            cost,
            "0.700000",
        )

        value = service.calculate_customer_value(
            provider="fal",
            model="fal-ai/kling-video/v2.5-turbo/pro/image-to-video",
            usage_quantity=10,
        )

        assert_decimal(
            value,
            "1.400000",
        )

        print(
            "Kling — 10 seconds: "
            "$0.70 cost -> $1.40 value."
        )

        # ---------------------------------
        # VEO 3 — 5 SECONDS
        # ---------------------------------

        cost = service.calculate_provider_cost(
            provider="fal",
            model="fal-ai/veo3/image-to-video",
            usage_quantity=5,
        )

        assert_decimal(
            cost,
            "2.000000",
        )

        value = service.calculate_customer_value(
            provider="fal",
            model="fal-ai/veo3/image-to-video",
            usage_quantity=5,
        )

        assert_decimal(
            value,
            "4.000000",
        )

        print(
            "Veo 3 — 5 seconds: "
            "$2.00 cost -> $4.00 value."
        )

        # ---------------------------------
        # OVI — 1 VIDEO
        # ---------------------------------

        cost = service.calculate_provider_cost(
            provider="fal",
            model="fal-ai/ovi/image-to-video",
            usage_quantity=1,
        )

        assert_decimal(
            cost,
            "0.200000",
        )

        value = service.calculate_customer_value(
            provider="fal",
            model="fal-ai/ovi/image-to-video",
            usage_quantity=1,
        )

        assert_decimal(
            value,
            "0.400000",
        )

        print(
            "Ovi — 1 video: "
            "$0.20 cost -> $0.40 value."
        )

        # ---------------------------------
        # SEEDREAM — 1 IMAGE
        # ---------------------------------

        cost = service.calculate_provider_cost(
            provider="fal",
            model="fal-ai/bytedance/seedream/v4/text-to-image",
            usage_quantity=1,
        )

        assert_decimal(
            cost,
            "0.030000",
        )

        value = service.calculate_customer_value(
            provider="fal",
            model="fal-ai/bytedance/seedream/v4/text-to-image",
            usage_quantity=1,
        )

        assert_decimal(
            value,
            "0.060000",
        )

        print(
            "Seedream V4 — 1 image: "
            "$0.03 cost -> $0.06 value."
        )

        # ---------------------------------
        # FLUX KONTEXT — 1 IMAGE
        # ---------------------------------

        cost = service.calculate_provider_cost(
            provider="fal",
            model="fal-ai/flux-pro/kontext",
            usage_quantity=1,
        )

        assert_decimal(
            cost,
            "0.040000",
        )

        value = service.calculate_customer_value(
            provider="fal",
            model="fal-ai/flux-pro/kontext",
            usage_quantity=1,
        )

        assert_decimal(
            value,
            "0.080000",
        )

        print(
            "Flux Kontext Pro — 1 image: "
            "$0.04 cost -> $0.08 value."
        )

        # ---------------------------------
        # NANOBANANA — 1 IMAGE
        # ---------------------------------

        cost = service.calculate_provider_cost(
            provider="fal",
            model="fal-ai/nano-banana",
            usage_quantity=1,
        )

        assert_decimal(
            cost,
            "0.039800",
        )

        value = service.calculate_customer_value(
            provider="fal",
            model="fal-ai/nano-banana",
            usage_quantity=1,
        )

        assert_decimal(
            value,
            "0.079600",
        )

        print(
            "Nanobanana — 1 image: "
            "$0.0398 cost -> $0.0796 value."
        )

        # ---------------------------------
        # QWEN — 2 MP
        # ---------------------------------

        cost = service.calculate_provider_cost(
            provider="fal",
            model="fal-ai/qwen-image",
            usage_quantity=2,
        )

        assert_decimal(
            cost,
            "0.040000",
        )

        value = service.calculate_customer_value(
            provider="fal",
            model="fal-ai/qwen-image",
            usage_quantity=2,
        )

        assert_decimal(
            value,
            "0.080000",
        )

        print(
            "Qwen — 2 MP: "
            "$0.04 cost -> $0.08 value."
        )

        # ---------------------------------
        # SEEDANCE — 1,000 TOKENS
        # ---------------------------------

        cost = service.calculate_provider_cost(
            provider="fal",
            model="bytedance/seedance-2.5/text-to-video",
            usage_quantity=1000,
        )

        assert_decimal(
            cost,
            "0.021400",
        )

        value = service.calculate_customer_value(
            provider="fal",
            model="bytedance/seedance-2.5/text-to-video",
            usage_quantity=1000,
        )

        assert_decimal(
            value,
            "0.042800",
        )

        print(
            "Seedance 2.5 — 1,000 tokens: "
            "$0.0214 cost -> $0.0428 value."
        )

        # ---------------------------------
        # SEEDANCE — 10,000 TOKENS
        # ---------------------------------

        cost = service.calculate_provider_cost(
            provider="fal",
            model="bytedance/seedance-2.5/text-to-video",
            usage_quantity=10000,
        )

        assert_decimal(
            cost,
            "0.214000",
        )

        value = service.calculate_customer_value(
            provider="fal",
            model="bytedance/seedance-2.5/text-to-video",
            usage_quantity=10000,
        )

        assert_decimal(
            value,
            "0.428000",
        )

        print(
            "Seedance 2.5 — 10,000 tokens: "
            "$0.214 cost -> $0.428 value."
        )

        # ---------------------------------
        # INVALID USAGE
        # ---------------------------------

        try:

            service.calculate_provider_cost(
                provider="fal",
                model="fal-ai/wan-25-preview/text-to-video",
                usage_quantity=0,
            )

            raise AssertionError(
                "Zero usage should have failed."
            )

        except ValueError:
            print(
                "Invalid usage rejected. OK"
            )

        # ---------------------------------
        # UNKNOWN MODEL
        # ---------------------------------

        try:

            service.calculate_provider_cost(
                provider="fal",
                model="unknown-model",
                usage_quantity=1,
            )

            raise AssertionError(
                "Unknown model should have failed."
            )

        except ValueError:
            print(
                "Unknown model rejected. OK"
            )

        print()
        print("==============================")
        print(
            "PRICING SERVICE TEST SUCCESSFUL"
        )
        print("==============================")

    finally:

        db.close()


if __name__ == "__main__":
    main()

# =========================================================================
# PYTEST SUITE FOR GLOBAL & CUSTOM TARGET GROSS MARGIN
# =========================================================================

WAN_MODEL = "fal-ai/wan-25-preview/text-to-video"
KLING_IMAGE_MODEL = "fal-ai/kling-video/v2.5-turbo/pro/image-to-video"
WAN_RATES = {"480p": 50000, "720p": 100000, "1080p": 150000}


def _seed_test_pricing(db):
    """Seed baseline ModelPricingDB records into test DB fixture."""
    db.add_all(
        [
            ModelPricingDB(
                id=f"wan-pricing-{uuid4().hex[:8]}",
                provider="fal",
                model=WAN_MODEL,
                input_type="text",
                output_type="video",
                billing_unit="second",
                billing_quantity=1,
                price_usd_micros=50000,
                generation_mode="text-to-video",
                source="fal.ai verified WAN pricing",
                pricing_parameters={"rates": WAN_RATES},
                is_active=True,
            ),
            ModelPricingDB(
                id=f"kling-pricing-{uuid4().hex[:8]}",
                provider="fal",
                model=KLING_IMAGE_MODEL,
                input_type="image",
                output_type="video",
                billing_unit="second",
                billing_quantity=1,
                price_usd_micros=70000,
                generation_mode="image-to-video",
                source="fal.ai verified Kling pricing",
                is_active=True,
            ),
        ]
    )
    db.flush()


def test_default_target_gross_margin_is_50_percent(db):
    """Verify that PricingService defaults to 50% (0.50) without arguments."""
    _seed_test_pricing(db)
    service = PricingService(db)

    assert service.target_gross_margin == Decimal("0.50")

    # Provider cost for 5s WAN 480p is $0.25
    cost = service.calculate_provider_cost(
        provider="fal",
        model=WAN_MODEL,
        usage_quantity=5,
        pricing_parameters={"resolution": "480p"},
    )
    assert cost == Decimal("0.250000")

    # With 50% margin: 0.25 / (1 - 0.50) = $0.50 (2.0x multiplier)
    value = service.calculate_customer_value(
        provider="fal",
        model=WAN_MODEL,
        usage_quantity=5,
        pricing_parameters={"resolution": "480p"},
    )
    assert value == Decimal("0.500000")


def test_configured_target_gross_margin_is_respected(db, monkeypatch):
    """Verify that setting TARGET_GROSS_MARGIN in settings is respected by default."""
    _seed_test_pricing(db)

    # Configure 60% gross margin (1 / (1 - 0.60) = 2.5x multiplier)
    monkeypatch.setattr(settings, "TARGET_GROSS_MARGIN", Decimal("0.60"))
    service = PricingService(db)
    assert service.target_gross_margin == Decimal("0.60")

    value = service.calculate_customer_value(
        provider="fal",
        model=WAN_MODEL,
        usage_quantity=5,
        pricing_parameters={"resolution": "480p"},
    )
    # 0.25 / (1 - 0.60) = 0.25 / 0.40 = $0.625000
    assert value == Decimal("0.625000")

    # Configure 20% gross margin (1 / (1 - 0.20) = 1.25x multiplier)
    monkeypatch.setattr(settings, "TARGET_GROSS_MARGIN", Decimal("0.20"))
    service_20 = PricingService(db)
    assert service_20.target_gross_margin == Decimal("0.20")

    value_20 = service_20.calculate_customer_value(
        provider="fal",
        model=WAN_MODEL,
        usage_quantity=5,
        pricing_parameters={"resolution": "480p"},
    )
    # 0.25 / (1 - 0.20) = 0.25 / 0.80 = $0.312500
    assert value_20 == Decimal("0.312500")


def test_explicit_constructor_override_is_respected(db, monkeypatch):
    """Verify that explicit target_gross_margin passed to constructor overrides settings."""
    _seed_test_pricing(db)
    # Global setting is 50%
    monkeypatch.setattr(settings, "TARGET_GROSS_MARGIN", Decimal("0.50"))

    # Explicit keyword argument override: 75% margin (4.0x multiplier)
    service_kw = PricingService(db, target_gross_margin=Decimal("0.75"))
    assert service_kw.target_gross_margin == Decimal("0.75")
    val_kw = service_kw.calculate_customer_value(
        provider="fal",
        model=WAN_MODEL,
        usage_quantity=5,
        pricing_parameters={"resolution": "480p"},
    )
    # 0.25 / (1 - 0.75) = $1.000000
    assert val_kw == Decimal("1.000000")

    # Explicit positional argument override: 40% margin
    service_pos = PricingService(db, Decimal("0.40"))
    assert service_pos.target_gross_margin == Decimal("0.40")
    val_pos = service_pos.calculate_customer_value(
        provider="fal",
        model=WAN_MODEL,
        usage_quantity=5,
        pricing_parameters={"resolution": "480p"},
    )
    # 0.25 / (1 - 0.40) = 0.25 / 0.60 = 0.416667
    assert val_pos == Decimal("0.416667")


def test_invalid_target_gross_margin_rejected(db):
    """Verify that invalid gross margins (< 0 or >= 1) raise ValueError."""
    with pytest.raises(ValueError, match="Target gross margin must be between 0 and 1"):
        PricingService(db, target_gross_margin=Decimal("-0.01"))

    with pytest.raises(ValueError, match="Target gross margin must be between 0 and 1"):
        PricingService(db, target_gross_margin=Decimal("1.0"))

    with pytest.raises(ValueError, match="Target gross margin must be between 0 and 1"):
        PricingService(db, target_gross_margin=Decimal("1.5"))


def test_settings_margin_validation():
    """Verify that Settings validates TARGET_GROSS_MARGIN boundary constraints."""
    # Valid margins
    s_default = Settings(_env_file=None)
    assert s_default.TARGET_GROSS_MARGIN == Decimal("0.50")

    s_zero = Settings(TARGET_GROSS_MARGIN=Decimal("0.0"), _env_file=None)
    assert s_zero.TARGET_GROSS_MARGIN == Decimal("0.0")

    s_custom = Settings(TARGET_GROSS_MARGIN=Decimal("0.65"), _env_file=None)
    assert s_custom.TARGET_GROSS_MARGIN == Decimal("0.65")

    # Invalid: < 0
    with pytest.raises(ValidationError):
        Settings(TARGET_GROSS_MARGIN=Decimal("-0.1"), _env_file=None)

    # Invalid: >= 1
    with pytest.raises(ValidationError):
        Settings(TARGET_GROSS_MARGIN=Decimal("1.0"), _env_file=None)

    with pytest.raises(ValidationError):
        Settings(TARGET_GROSS_MARGIN=Decimal("1.5"), _env_file=None)


def test_default_50_percent_preserves_all_baseline_prices(db):
    """Verify that default margin preserves exact prices across resolutions and models."""
    _seed_test_pricing(db)
    service = PricingService(db)

    # WAN 480p: $0.05/s * 5s = $0.25 cost -> $0.50 customer value (50 credits)
    _, cost_480, val_480, _ = service.estimate_request(
        provider="fal",
        model=WAN_MODEL,
        generation_mode="text-to-video",
        duration_seconds=5,
        resolution="480p",
        aspect_ratio="16:9",
        generate_audio=False,
    )
    assert cost_480 == Decimal("0.250000")
    assert val_480 == Decimal("0.500000")

    # WAN 720p: $0.10/s * 5s = $0.50 cost -> $1.00 customer value (100 credits)
    _, cost_720, val_720, _ = service.estimate_request(
        provider="fal",
        model=WAN_MODEL,
        generation_mode="text-to-video",
        duration_seconds=5,
        resolution="720p",
        aspect_ratio="16:9",
        generate_audio=False,
    )
    assert cost_720 == Decimal("0.500000")
    assert val_720 == Decimal("1.000000")

    # WAN 1080p: $0.15/s * 5s = $0.75 cost -> $1.50 customer value (150 credits)
    _, cost_1080, val_1080, _ = service.estimate_request(
        provider="fal",
        model=WAN_MODEL,
        generation_mode="text-to-video",
        duration_seconds=5,
        resolution="1080p",
        aspect_ratio="16:9",
        generate_audio=False,
    )
    assert cost_1080 == Decimal("0.750000")
    assert val_1080 == Decimal("1.500000")

    # Kling 5s: $0.07/s * 5s = $0.35 cost -> $0.70 customer value (70 credits)
    _, cost_kling, val_kling, _ = service.estimate_request(
        provider="fal",
        model=KLING_IMAGE_MODEL,
        generation_mode="image-to-video",
        duration_seconds=5,
        resolution=None,
        aspect_ratio=None,
        generate_audio=False,
    )
    assert cost_kling == Decimal("0.350000")
    assert val_kling == Decimal("0.700000")
