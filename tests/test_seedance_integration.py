from dataclasses import replace
from decimal import Decimal

import pytest

from backend.config import settings
from backend.database.models import UserDB, VideoJobDB
from backend.database.repository import ModelPricingRepository
from backend.providers.fal import FalVideoProvider
from backend.providers.registry import get_model
from backend.services.credit_service import CreditService
from backend.services.pricing_service import PricingService
from backend.services.video_creation_service import VideoCreationService
from backend.services.video_catalog import VIDEO_OPTIONS
from backend.api import routes as video_routes
from backend.providers.router import VideoModelRouter


TEXT_MODEL = "bytedance/seedance-2.5/us/text-to-video"
IMAGE_MODEL = "bytedance/seedance-2.5/image-to-video"


def test_seedance_model_capabilities_and_endpoints():
    model = get_model("seedance-2.5")

    assert model.fal_model_id == TEXT_MODEL
    assert model.fal_image_model_id is None
    assert model.supports_text_to_video
    assert not model.supports_image_to_video
    assert model.supported_durations == tuple(range(4, 31))
    assert model.supported_resolutions == ("480p", "720p")


def test_veo_models_remain_disabled_until_verified():
    for model_name in ("veo-3.1-fast", "veo-3.1-standard"):
        model = get_model(model_name)
        assert not model.enabled
        assert model.availability_reason
    assert not get_model("seedance").enabled
    assert not get_model("veo").enabled


def test_seedance_request_validation_checks_duration_and_settings(monkeypatch):
    monkeypatch.setattr(settings, "FAL_KEY", "test-key")
    options = tuple(
        replace(option, enabled=True, unavailable_reason=None)
        if option.model in (TEXT_MODEL, IMAGE_MODEL)
        else option
        for option in VIDEO_OPTIONS
    )
    monkeypatch.setattr(video_routes, "VIDEO_OPTIONS", options)

    generation_settings, option = video_routes._resolve_video_option(
        provider="fal",
        model=TEXT_MODEL,
        mode="text-to-video",
        duration_seconds=4,
        resolution="720p",
        aspect_ratio="16:9",
        generate_audio=True,
    )
    assert option.model == TEXT_MODEL
    assert generation_settings == {
        "resolution": "720p",
        "aspect_ratio": "16:9",
        "generate_audio": True,
    }

    with pytest.raises(ValueError, match="duration is unavailable"):
        video_routes._resolve_video_option(
            provider="fal",
            model=TEXT_MODEL,
            mode="text-to-video",
            duration_seconds=31,
            resolution="720p",
            aspect_ratio="16:9",
            generate_audio=True,
        )

    with pytest.raises(ValueError, match="supported video resolution"):
        video_routes._resolve_video_option(
            provider="fal",
            model=TEXT_MODEL,
            mode="text-to-video",
            duration_seconds=4,
            resolution="1080p",
            aspect_ratio="16:9",
            generate_audio=True,
        )


def test_fal_model_requires_configured_key(monkeypatch):
    monkeypatch.setattr(settings, "FAL_KEY", "")

    with pytest.raises(ValueError, match="FAL_KEY is not configured"):
        video_routes._resolve_video_option(
            provider="fal",
            model="fal-ai/wan-25-preview/text-to-video",
            mode="text-to-video",
            duration_seconds=5,
            resolution=None,
            aspect_ratio=None,
            generate_audio=None,
        )


def test_router_does_not_select_fal_models_without_credentials(monkeypatch):
    monkeypatch.setattr(settings, "FAL_KEY", "")
    monkeypatch.setattr(settings, "VIDEO_PROVIDER", "huggingface")

    with pytest.raises(ValueError, match="No video model"):
        VideoModelRouter().select_model(duration_seconds=5)


@pytest.mark.parametrize(
    ("model_id", "image_url"),
    ((TEXT_MODEL, None), (IMAGE_MODEL, "https://fal.media/input.png")),
)
def test_seedance_fal_arguments_include_generation_settings(model_id, image_url):
    model = get_model("seedance-2.5")
    if model_id == IMAGE_MODEL:
        model = replace(model, fal_model_id=model.fal_image_model_id)
    provider = object.__new__(FalVideoProvider)
    provider.model = model

    arguments = provider._build_generation_arguments(
        prompt="A slow cinematic shot.",
        duration_seconds=4,
        image_url=image_url,
        generation_settings={
            "resolution": "720p",
            "aspect_ratio": "16:9",
            "generate_audio": True,
        },
    )

    assert arguments == {
        "prompt": "A slow cinematic shot.",
        **({"image_url": image_url} if image_url else {}),
        "resolution": "720p",
        "aspect_ratio": "16:9",
        "generate_audio": True,
        "duration": "4",
    }


def test_seedance_token_pricing_uses_resolution_aspect_and_duration(db):
    ModelPricingRepository(db).create(
        pricing_id="seedance-token-pricing-test",
        provider="fal",
        model=TEXT_MODEL,
        input_type="text",
        output_type="video",
        billing_unit="token",
        billing_quantity=1000,
        price_usd_micros=21400,
        generation_mode="text-to-video",
        source="fal.ai Seedance 2.5 published pricing",
        pricing_parameters={
            "rate_basis": "height * width * duration_seconds * 24 / 1024"
        },
    )

    usage, provider_cost, customer_value, _ = (
        PricingService(db).estimate_request(
            provider="fal",
            model=TEXT_MODEL,
            generation_mode="text-to-video",
            duration_seconds=4,
            resolution="720p",
            aspect_ratio="16:9",
            generate_audio=True,
        )
    )

    assert usage == Decimal("86400")
    assert provider_cost == Decimal("1.848960")
    assert customer_value == Decimal("3.697920")


def test_seedance_token_pricing_requires_resolution_and_aspect(db):
    ModelPricingRepository(db).create(
        pricing_id="seedance-token-pricing-missing-settings-test",
        provider="fal",
        model=IMAGE_MODEL,
        input_type="image",
        output_type="video",
        billing_unit="token",
        billing_quantity=1000,
        price_usd_micros=21400,
        generation_mode="image-to-video",
        source="fal.ai Seedance 2.5 published pricing",
    )

    with pytest.raises(ValueError, match="explicit resolution and aspect ratio"):
        PricingService(db).estimate_request(
            provider="fal",
            model=IMAGE_MODEL,
            generation_mode="image-to-video",
            duration_seconds=4,
            resolution=None,
            aspect_ratio=None,
            generate_audio=True,
        )


def test_seedance_estimate_is_persisted_and_credits_are_charged(db):
    ModelPricingRepository(db).create(
        pricing_id="seedance-token-billing-test",
        provider="fal",
        model=TEXT_MODEL,
        input_type="text",
        output_type="video",
        billing_unit="token",
        billing_quantity=1000,
        price_usd_micros=21400,
        generation_mode="text-to-video",
        source="fal.ai Seedance 2.5 published pricing",
    )
    user = UserDB(
        id="seedance-billing-test-user",
        email="seedance-billing-test@example.com",
        password_hash="unused",
    )
    db.add(user)
    db.flush()
    credits = CreditService(db)
    credits.grant_credits(
        user_id=user.id,
        amount_microcredits=100000,
        entry_type="subscription",
        reference_id="seedance-billing-test-credit",
    )

    job, customer_value, charged_microcredits = (
        VideoCreationService(db).create_video_job(
            user_id=user.id,
            prompt="A test shot.",
            provider="fal",
            model=TEXT_MODEL,
            duration_seconds=4,
            generation_mode="text-to-video",
            generation_settings={
                "resolution": "720p",
                "aspect_ratio": "16:9",
                "generate_audio": True,
            },
        )
    )

    saved_job = db.get(VideoJobDB, job.id)
    assert saved_job is not None
    assert saved_job.generation_settings["resolution"] == "720p"
    assert saved_job.estimated_cost_usd_micros == 1_848_960
    assert saved_job.cost_status == "estimated"
    assert customer_value == Decimal("3.697920")
    assert charged_microcredits == 36979
    assert credits.get_balance(user.id) == 63021


def test_job_budget_rejects_estimate_before_charging(db, monkeypatch):
    ModelPricingRepository(db).create(
        pricing_id="wan-budget-test",
        provider="fal",
        model="fal-ai/wan-25-preview/text-to-video",
        input_type="text",
        output_type="video",
        billing_unit="second",
        billing_quantity=1,
        price_usd_micros=50000,
        generation_mode="text-to-video",
        pricing_parameters={
            "rates": {
                "480p": 50000,
                "720p": 100000,
                "1080p": 150000,
            },
        },
    )
    user = UserDB(
        id="video-budget-test-user",
        email="video-budget-test@example.com",
        password_hash="unused",
    )
    db.add(user)
    db.flush()
    credits = CreditService(db)
    credits.grant_credits(
        user_id=user.id,
        amount_microcredits=100000,
        entry_type="subscription",
        reference_id="video-budget-test-credit",
    )
    monkeypatch.setattr(settings, "VIDEO_MAX_JOB_COST_USD", 0.20)

    with pytest.raises(ValueError, match="per-job testing budget"):
        VideoCreationService(db).create_video_job(
            user_id=user.id,
            prompt="A budget test.",
            provider="fal",
            model="fal-ai/wan-25-preview/text-to-video",
            duration_seconds=5,
            generation_settings={
                "resolution": "720p",
                "aspect_ratio": "16:9",
            },
        )

    assert db.query(VideoJobDB).count() == 0
    assert credits.get_balance(user.id) == 100000


def test_monthly_budget_rejects_estimate_before_charging(db, monkeypatch):
    ModelPricingRepository(db).create(
        pricing_id="wan-monthly-budget-test",
        provider="fal",
        model="fal-ai/wan-25-preview/text-to-video",
        input_type="text",
        output_type="video",
        billing_unit="second",
        billing_quantity=1,
        price_usd_micros=50000,
        generation_mode="text-to-video",
        pricing_parameters={
            "rates": {
                "480p": 50000,
                "720p": 100000,
                "1080p": 150000,
            },
        },
    )
    user = UserDB(
        id="video-monthly-budget-test-user",
        email="video-monthly-budget-test@example.com",
        password_hash="unused",
    )
    db.add(user)
    db.flush()
    credits = CreditService(db)
    credits.grant_credits(
        user_id=user.id,
        amount_microcredits=100000,
        entry_type="subscription",
        reference_id="video-monthly-budget-test-credit",
    )
    monkeypatch.setattr(settings, "VIDEO_MAX_JOB_COST_USD", 5.0)
    monkeypatch.setattr(settings, "VIDEO_MAX_USER_MONTHLY_COST_USD", 0.20)

    with pytest.raises(ValueError, match="monthly testing budget"):
        VideoCreationService(db).create_video_job(
            user_id=user.id,
            prompt="A budget test.",
            provider="fal",
            model="fal-ai/wan-25-preview/text-to-video",
            duration_seconds=5,
            generation_settings={
                "resolution": "720p",
                "aspect_ratio": "16:9",
            },
        )

    assert db.query(VideoJobDB).count() == 0
    assert credits.get_balance(user.id) == 100000
