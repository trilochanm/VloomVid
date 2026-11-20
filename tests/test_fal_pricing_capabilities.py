from dataclasses import replace
from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend.api.app import app
from backend.api import routes as video_routes
from backend.auth.dependencies import get_current_user
from backend.config import settings
from backend.database.connection import get_db
from backend.database.models import (
    ModelPricingDB,
    UserDB,
    VideoJobDB,
)
from backend.providers.fal import FalVideoProvider
from backend.providers.cost import VideoCostEstimator
from backend.providers.registry import get_model
from backend.providers.router import VideoModelRouter
from backend.services.credit_service import CreditService
from backend.services.pricing_service import PricingService
from backend.services.video_creation_service import VideoCreationService


WAN_MODEL = "fal-ai/wan-25-preview/text-to-video"
KLING_IMAGE_MODEL = "fal-ai/kling-video/v2.5-turbo/pro/image-to-video"
WAN_RATES = {"480p": 50000, "720p": 100000, "1080p": 150000}


def add_pricing_records(db):
    db.add_all(
        [
            ModelPricingDB(
                id=f"wan-pricing-{uuid4().hex}",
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
                id=f"kling-pricing-{uuid4().hex}",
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


@pytest.mark.parametrize(
    ("resolution", "expected_cost"),
    (
        ("480p", Decimal("0.250000")),
        ("720p", Decimal("0.500000")),
        ("1080p", Decimal("0.750000")),
    ),
)
def test_wan_pricing_is_resolution_based(db, resolution, expected_cost):
    add_pricing_records(db)

    _, provider_cost, _, _ = PricingService(db).estimate_request(
        provider="fal",
        model=WAN_MODEL,
        generation_mode="text-to-video",
        duration_seconds=5,
        resolution=resolution,
        aspect_ratio="16:9",
        generate_audio=None,
    )

    assert provider_cost == expected_cost


def test_wan_requires_explicit_supported_resolution(db):
    add_pricing_records(db)

    with pytest.raises(ValueError, match="explicit supported resolution"):
        PricingService(db).estimate_request(
            provider="fal",
            model=WAN_MODEL,
            generation_mode="text-to-video",
            duration_seconds=5,
            resolution=None,
            aspect_ratio="16:9",
            generate_audio=None,
        )

    with pytest.raises(ValueError, match="Pricing is unavailable"):
        PricingService(db).estimate_request(
            provider="fal",
            model=WAN_MODEL,
            generation_mode="text-to-video",
            duration_seconds=5,
            resolution="4K",
            aspect_ratio="16:9",
            generate_audio=None,
        )


def test_wan_registry_and_provider_arguments_match_verified_capabilities():
    model = get_model("wan")
    provider = object.__new__(FalVideoProvider)
    provider.model = model
    estimator = VideoCostEstimator()

    assert model.supported_durations == (5, 10)
    assert model.supported_resolutions == ("480p", "720p", "1080p")
    assert model.supported_aspect_ratios == ("16:9", "9:16", "1:1")
    assert VideoModelRouter._supports_resolution(model, "480p")
    assert estimator.estimate(
        model,
        duration_seconds=5,
        resolution="480p",
    ) == 0.25
    assert estimator.estimate(
        model,
        duration_seconds=5,
        resolution="720p",
    ) == 0.5
    assert estimator.estimate(
        model,
        duration_seconds=5,
        resolution="1080p",
    ) == 0.75

    arguments = provider._build_generation_arguments(
        prompt="A test prompt.",
        duration_seconds=10,
        generation_settings={
            "resolution": "1080p",
            "aspect_ratio": "1:1",
        },
    )
    assert arguments == {
        "prompt": "A test prompt.",
        "resolution": "1080p",
        "aspect_ratio": "1:1",
        "duration": "10",
    }


def test_wan_rejects_unsupported_resolution_and_aspect_ratio(monkeypatch):
    monkeypatch.setattr(settings, "FAL_KEY", "test-key")
    model = get_model("wan")
    provider = object.__new__(FalVideoProvider)
    provider.model = model

    for settings_for_generation in (
        {"resolution": "4K", "aspect_ratio": "16:9"},
        {"resolution": "720p", "aspect_ratio": "4:3"},
    ):
        with pytest.raises(ValueError, match="supported"):
            provider._build_generation_arguments(
                prompt="A test prompt.",
                duration_seconds=5,
                generation_settings=settings_for_generation,
            )

    with pytest.raises(ValueError, match="Select a supported video resolution"):
        video_routes._resolve_video_option(
            provider="fal",
            model=WAN_MODEL,
            mode="text-to-video",
            duration_seconds=5,
            resolution="4K",
            aspect_ratio="16:9",
            generate_audio=None,
        )


@pytest.mark.parametrize(
    ("duration", "expected_cost"),
    (
        (5, Decimal("0.350000")),
        (10, Decimal("0.700000")),
    ),
)
def test_kling_duration_pricing_matches_fixed_plus_incremental_rate(
    db, duration, expected_cost
):
    add_pricing_records(db)

    _, provider_cost, _, _ = PricingService(db).estimate_request(
        provider="fal",
        model=KLING_IMAGE_MODEL,
        generation_mode="image-to-video",
        duration_seconds=duration,
        resolution=None,
        aspect_ratio=None,
        generate_audio=None,
    )

    assert provider_cost == expected_cost


def test_kling_does_not_claim_controllable_audio():
    kling = get_model("kling")
    option = next(
        option
        for option in video_routes.VIDEO_OPTIONS
        if option.model == KLING_IMAGE_MODEL
    )

    assert kling.supports_audio is False
    assert kling.supports_dialogue is False
    assert kling.max_resolution is None
    assert not VideoModelRouter._supports_resolution(kling, "1080p")
    assert option.supports_audio is False

    image_model = replace(kling, fal_model_id=kling.fal_image_model_id)
    provider = object.__new__(FalVideoProvider)
    provider.model = image_model

    with pytest.raises(ValueError, match="controllable audio"):
        provider._build_generation_arguments(
            prompt="Animate the image.",
            duration_seconds=5,
            image_url="https://example.invalid/image.png",
            generation_settings={"generate_audio": True},
        )


def test_options_api_prices_selected_wan_resolution_and_budget(
    db, monkeypatch
):
    add_pricing_records(db)
    monkeypatch.setattr(settings, "FAL_KEY", "test-key")
    monkeypatch.setattr(settings, "VIDEO_MAX_JOB_COST_USD", 0.70)

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    try:
        with TestClient(app) as client:
            response = client.get(
                "/api/v1/videos/options",
                params={
                    "duration_seconds": 5,
                    "resolution": "1080p",
                    "aspect_ratio": "1:1",
                },
            )
        assert response.status_code == 200
        options = response.json()["models"]
        wan = next(option for option in options if option["model"] == WAN_MODEL)
        kling = next(
            option for option in options
            if option["model"] == KLING_IMAGE_MODEL
        )
        assert "estimated_cost_usd_by_duration" not in wan
        assert "pricing_source" not in wan
        assert wan["estimated_credits_by_duration"] == {
            "5": 150.0,
            "10": 300.0,
        }
        assert wan["within_job_budget"] is False
        assert wan["durations_seconds"] == [5, 10]
        assert kling["supports_audio"] is False
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_job_budget_uses_selected_wan_resolution_before_charging(
    db, monkeypatch
):
    add_pricing_records(db)
    user = UserDB(
        id=f"wan-budget-user-{uuid4().hex}",
        email=f"wan-budget-{uuid4().hex}@example.com",
        password_hash="unused",
    )
    db.add(user)
    db.flush()
    credits = CreditService(db)
    credits.grant_credits(
        user_id=user.id,
        amount_microcredits=100000,
        entry_type="subscription",
        reference_id=f"wan-budget-credit-{uuid4().hex}",
    )
    monkeypatch.setattr(settings, "VIDEO_MAX_JOB_COST_USD", 0.70)

    with pytest.raises(ValueError, match="per-job testing budget"):
        VideoCreationService(db).create_video_job(
            user_id=user.id,
            prompt="A budget test.",
            provider="fal",
            model=WAN_MODEL,
            duration_seconds=5,
            generation_settings={
                "resolution": "1080p",
                "aspect_ratio": "16:9",
            },
        )

    assert db.query(VideoJobDB).count() == 0
    assert credits.get_balance(user.id) == 100000
