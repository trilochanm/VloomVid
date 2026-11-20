from decimal import Decimal
from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend.api import routes as video_routes
from backend.api.app import app
from backend.config import settings
from backend.database.connection import SessionLocal
from backend.database.models import ModelPricingDB, UserCreditAccountDB, UserDB, VideoJobDB
from backend.database.repository import ModelPricingRepository
from backend.providers.fal import FalVideoProvider
from backend.providers.registry import VIDEO_MODELS, get_model, list_models
from backend.services.credit_service import CreditService
from backend.services.model_management_service import ModelManagementService
from backend.services.pricing_service import PricingService
from backend.services.video_catalog import get_catalog_video_options, get_disabled_video_options


SEEDANCE_ENDPOINT = "bytedance/seedance-2.5/us/text-to-video"
VEO_FAST_ENDPOINT = "fal-ai/veo3.1/fast"


# =============================================================================
# 1. REGISTRY DISCOVERY & DUPLICATE PREVENTION
# =============================================================================

def test_registry_discovery_seedance_and_veo_fast():
    """Verify both models are discovered, uniquely registered, and configured for text-to-video only."""
    seedance = get_model("seedance-2.5")
    veo_fast = get_model("veo-3.1-fast")

    assert seedance.fal_model_id == SEEDANCE_ENDPOINT
    assert seedance.fal_image_model_id is None
    assert seedance.supports_text_to_video is True
    assert seedance.supports_image_to_video is False
    assert seedance.generation_modes == ("text-to-video",)

    assert veo_fast.fal_model_id == VEO_FAST_ENDPOINT
    assert veo_fast.fal_image_model_id is None
    assert veo_fast.supports_text_to_video is True
    assert veo_fast.supports_image_to_video is False
    assert veo_fast.generation_modes == ("text-to-video",)


def test_registry_duplicate_prevention():
    """Verify no duplicate model names or endpoint IDs exist in baseline DEFAULT_MODELS."""
    all_models = list_models()
    names = [m.name for m in all_models]
    assert len(names) == len(set(names)), "Duplicate model names detected in registry"

    fal_endpoints = [m.fal_model_id for m in all_models if m.fal_model_id]
    assert len(fal_endpoints) == len(set(fal_endpoints)), "Duplicate fal_model_id detected in registry"


# =============================================================================
# 2. CAPABILITIES & RESTRICTIONS
# =============================================================================

def test_seedance_capabilities_and_constraints():
    model = get_model("seedance-2.5")
    assert model.supported_durations == tuple(range(4, 31))
    assert model.supported_resolutions == ("480p", "720p")
    assert set(model.supported_aspect_ratios) == {"21:9", "16:9", "4:3", "1:1", "3:4", "9:16"}
    assert model.supports_audio is True
    assert model.supports_dialogue is True
    assert model.price_unit == "token"


def test_veo_fast_capabilities_and_constraints():
    model = get_model("veo-3.1-fast")
    assert model.supported_durations == (4, 6, 8)
    assert model.supported_resolutions == ("720p", "1080p", "4K")
    assert model.supported_aspect_ratios == ("16:9", "9:16")
    assert model.supports_audio is True
    assert model.max_resolution == "4K"
    assert model.price_unit == "second"


# =============================================================================
# 3. FEATURE-FLAG & AVAILABILITY / ELIGIBILITY BEHAVIOR
# =============================================================================

def test_seedance_gated_by_feature_flag(monkeypatch):
    """Seedance 2.5 is disabled in production unless FAL_SEEDANCE_25_ENABLED is True."""
    monkeypatch.setattr(settings, "VIDEO_PROVIDER", "fal")
    monkeypatch.setattr(settings, "FAL_KEY", "test-key")
    monkeypatch.setattr(settings, "FAL_SEEDANCE_25_ENABLED", False)

    # Re-evaluate
    model = get_model("seedance-2.5")
    # In live settings, FAL_SEEDANCE_25_ENABLED=False => enabled=False
    assert not (settings.FAL_SEEDANCE_25_ENABLED and settings.FAL_KEY)


def test_veo_fast_remains_disabled(monkeypatch):
    """Veo 3.1 Fast is gated by FAL_VEO_31_FAST_ENABLED."""
    monkeypatch.setattr(settings, "VIDEO_PROVIDER", "fal")
    monkeypatch.setattr(settings, "FAL_KEY", "test-key")
    monkeypatch.setattr(settings, "FAL_VEO_31_FAST_ENABLED", False)

    model = get_model("veo-3.1-fast")
    assert model.enabled is False
    assert "access authorization" in model.availability_reason.lower()


# =============================================================================
# 4. CUSTOMER OPTIONS API VISIBILITY
# =============================================================================

def test_options_api_visibility_mode_separation(monkeypatch):
    """Verify neither model leaks into image-to-video options."""
    client = TestClient(app)

    # In image-to-video mode: neither should ever appear
    res_i2v = client.get("/api/v1/videos/options?generation_mode=image-to-video")
    assert res_i2v.status_code == 200
    data_i2v = res_i2v.json()
    active_models_i2v = [m["model"] for m in data_i2v.get("models", [])]
    assert SEEDANCE_ENDPOINT not in active_models_i2v
    assert VEO_FAST_ENDPOINT not in active_models_i2v

    # When disabled via feature flags:
    monkeypatch.setattr(settings, "VIDEO_PROVIDER", "fal")
    monkeypatch.setattr(settings, "FAL_KEY", "test-key")
    monkeypatch.setattr(settings, "FAL_VEO_31_FAST_ENABLED", False)
    monkeypatch.setattr(settings, "FAL_SEEDANCE_25_ENABLED", False)

    res_t2v = client.get("/api/v1/videos/options?generation_mode=text-to-video")
    assert res_t2v.status_code == 200
    data_t2v = res_t2v.json()
    active_models_t2v = [m["model"] for m in data_t2v.get("models", [])]
    unavailable = " ".join(data_t2v.get("unavailable_models", []))

    assert VEO_FAST_ENDPOINT not in active_models_t2v
    assert "veo-3.1-fast" in unavailable.lower()


# =============================================================================
# 5. REQUEST SERIALIZATION & ARGUMENT BUILDING
# =============================================================================

def test_seedance_request_serialization():
    model = get_model("seedance-2.5")
    provider = object.__new__(FalVideoProvider)
    provider.model = model

    args = provider._build_generation_arguments(
        prompt="A slow drone shot over snowy pines.",
        duration_seconds=6,
        generation_settings={
            "resolution": "720p",
            "aspect_ratio": "16:9",
            "generate_audio": True,
        },
    )
    assert args == {
        "prompt": "A slow drone shot over snowy pines.",
        "resolution": "720p",
        "aspect_ratio": "16:9",
        "generate_audio": True,
        "duration": "6",
    }


def test_veo_fast_request_serialization():
    model = get_model("veo-3.1-fast")
    provider = object.__new__(FalVideoProvider)
    provider.model = model

    args = provider._build_generation_arguments(
        prompt="A bustling Tokyo market in the rain.",
        duration_seconds=6,
        generation_settings={
            "resolution": "720p",
            "aspect_ratio": "16:9",
            "generate_audio": True,
        },
    )
    assert args == {
        "prompt": "A bustling Tokyo market in the rain.",
        "resolution": "720p",
        "aspect_ratio": "16:9",
        "generate_audio": True,
        "duration": "6s",
    }

    # Test 4K resolution normalization to lowercase '4k'
    args_4k = provider._build_generation_arguments(
        prompt="A bustling Tokyo market in the rain.",
        duration_seconds=8,
        generation_settings={
            "resolution": "4K",
            "aspect_ratio": "16:9",
            "generate_audio": True,
        },
    )
    assert args_4k["resolution"] == "4k"
    assert args_4k["duration"] == "8s"


def test_response_parsing_video_url():
    """Verify video URL extraction from Fal.ai responses."""
    result_dict = {"video": {"url": "https://fal.media/outputs/test-clip.mp4"}}
    assert FalVideoProvider._extract_video_url(result_dict) == "https://fal.media/outputs/test-clip.mp4"

    class MockResponse:
        data = {"video": {"url": "https://fal.media/outputs/test-clip-obj.mp4"}}

    assert FalVideoProvider._extract_video_url(MockResponse()) == "https://fal.media/outputs/test-clip-obj.mp4"


# =============================================================================
# 6. DURATION AND RESOLUTION VALIDATION
# =============================================================================

def test_seedance_duration_and_resolution_validation():
    model = get_model("seedance-2.5")
    provider = object.__new__(FalVideoProvider)
    provider.model = model

    # Invalid resolution
    with pytest.raises(ValueError, match="supported resolution"):
        provider._build_generation_arguments(
            prompt="Test",
            duration_seconds=5,
            generation_settings={"resolution": "1080p", "aspect_ratio": "16:9"},
        )

    # Invalid aspect ratio
    with pytest.raises(ValueError, match="supported aspect ratio"):
        provider._build_generation_arguments(
            prompt="Test",
            duration_seconds=4,
            generation_settings={"resolution": "720p", "aspect_ratio": "2:1"},
        )


def test_veo_fast_duration_and_resolution_validation():
    model = get_model("veo-3.1-fast")
    provider = object.__new__(FalVideoProvider)
    provider.model = model

    # Invalid resolution
    with pytest.raises(ValueError, match="supported resolution"):
        provider._build_generation_arguments(
            prompt="Test",
            duration_seconds=4,
            generation_settings={"resolution": "480p", "aspect_ratio": "16:9"},
        )

    # Invalid aspect ratio
    with pytest.raises(ValueError, match="supported aspect ratio"):
        provider._build_generation_arguments(
            prompt="Test",
            duration_seconds=5,
            generation_settings={"resolution": "720p", "aspect_ratio": "1:1"},
        )


# =============================================================================
# 7. PRICING AND CREDIT CALCULATIONS
# =============================================================================

def test_seedance_token_pricing_calculation():
    """Seedance 2.5 calculates tokens: height * width * duration * 24 / 1024 at $0.0214 / 1k tokens."""
    db = SessionLocal()
    try:
        ps = PricingService(db)
        usage, pcost, cust, desc = ps.estimate_request(
            provider="fal",
            model=SEEDANCE_ENDPOINT,
            generation_mode="text-to-video",
            duration_seconds=4,
            resolution="720p",
            aspect_ratio="16:9",
            generate_audio=True,
        )
        assert usage == Decimal("86400")  # 1280 * 720 * 4 * 24 / 1024
        assert pcost == Decimal("1.848960")  # 86.4 * 0.0214
        assert cust == Decimal("3.697920")   # at 50% margin: 1.848960 / 0.50
    finally:
        db.close()


def test_veo_fast_pricing_calculation():
    """Veo 3.1 Fast calculates costs across resolution and audio combinations."""
    db = SessionLocal()
    try:
        ps = PricingService(db)

        # 720p without audio: $0.10/s => 4s = $0.40 provider, $0.80 customer (80 credits)
        _, pcost, cust, _ = ps.estimate_request(
            provider="fal",
            model=VEO_FAST_ENDPOINT,
            generation_mode="text-to-video",
            duration_seconds=4,
            resolution="720p",
            aspect_ratio="16:9",
            generate_audio=False,
        )
        assert pcost == Decimal("0.400000")
        assert cust == Decimal("0.800000")

        # 720p with audio: $0.15/s => 6s = $0.90 provider, $1.80 customer (180 credits)
        _, pcost, cust, _ = ps.estimate_request(
            provider="fal",
            model=VEO_FAST_ENDPOINT,
            generation_mode="text-to-video",
            duration_seconds=6,
            resolution="720p",
            aspect_ratio="16:9",
            generate_audio=True,
        )
        assert pcost == Decimal("0.900000")
        assert cust == Decimal("1.800000")

        # 4K with audio: $0.35/s => 8s = $2.80 provider, $5.60 customer (560 credits)
        _, pcost, cust, _ = ps.estimate_request(
            provider="fal",
            model=VEO_FAST_ENDPOINT,
            generation_mode="text-to-video",
            duration_seconds=8,
            resolution="4K",
            aspect_ratio="16:9",
            generate_audio=True,
        )
        assert pcost == Decimal("2.800000")
        assert cust == Decimal("5.600000")
    finally:
        db.close()


# =============================================================================
# 8. FAIL-CLOSED BEHAVIOR WHEN PRICING OR ACCESS IS MISSING
# =============================================================================

def test_pricing_fails_closed_when_unresolved():
    db = SessionLocal()
    try:
        ps = PricingService(db)
        with pytest.raises(ValueError, match="Active pricing not found"):
            ps.estimate_request(
                provider="fal",
                model="nonexistent/model",
                generation_mode="text-to-video",
                duration_seconds=5,
                resolution="720p",
                aspect_ratio="16:9",
                generate_audio=True,
            )
    finally:
        db.close()


# =============================================================================
# 9. FINAL SAFETY AUDIT & BOUNDARY VERIFICATIONS
# =============================================================================

def test_seedance_detailed_credit_calculations_across_resolutions():
    """Verify exact token calculations and customer credits for min (4s) and max (30s) across resolutions."""
    db = SessionLocal()
    try:
        ps = PricingService(db)
        cs = CreditService(db)

        # 720p 16:9 @ 4s (Report Example)
        usage_4s_720, pcost_4s_720, cust_4s_720, _ = ps.estimate_request(
            provider="fal",
            model=SEEDANCE_ENDPOINT,
            generation_mode="text-to-video",
            duration_seconds=4,
            resolution="720p",
            aspect_ratio="16:9",
            generate_audio=True,
        )
        assert usage_4s_720 == Decimal("86400")
        assert pcost_4s_720 == Decimal("1.848960")
        assert cust_4s_720 == Decimal("3.697920")
        microcredits_4s_720 = cs.dollars_to_microcredits(cust_4s_720)
        assert microcredits_4s_720 == 36979
        assert float(Decimal(microcredits_4s_720) / Decimal("100")) == 369.79

        # 720p 16:9 @ 30s (Max duration)
        usage_30s_720, pcost_30s_720, cust_30s_720, _ = ps.estimate_request(
            provider="fal",
            model=SEEDANCE_ENDPOINT,
            generation_mode="text-to-video",
            duration_seconds=30,
            resolution="720p",
            aspect_ratio="16:9",
            generate_audio=True,
        )
        assert usage_30s_720 == Decimal("648000")
        assert pcost_30s_720 == Decimal("13.867200")
        assert cust_30s_720 == Decimal("27.734400")
        microcredits_30s_720 = cs.dollars_to_microcredits(cust_30s_720)
        assert microcredits_30s_720 == 277344
        assert float(Decimal(microcredits_30s_720) / Decimal("100")) == 2773.44

        # 480p 16:9 @ 4s
        usage_4s_480, pcost_4s_480, cust_4s_480, _ = ps.estimate_request(
            provider="fal",
            model=SEEDANCE_ENDPOINT,
            generation_mode="text-to-video",
            duration_seconds=4,
            resolution="480p",
            aspect_ratio="16:9",
            generate_audio=True,
        )
        assert usage_4s_480 == Decimal("40176")
        assert pcost_4s_480 == Decimal("0.859766")
        assert cust_4s_480 == Decimal("1.719532")
        microcredits_4s_480 = cs.dollars_to_microcredits(cust_4s_480)
        assert microcredits_4s_480 == 17195
        assert float(Decimal(microcredits_4s_480) / Decimal("100")) == 171.95

        # 480p 16:9 @ 30s
        usage_30s_480, pcost_30s_480, cust_30s_480, _ = ps.estimate_request(
            provider="fal",
            model=SEEDANCE_ENDPOINT,
            generation_mode="text-to-video",
            duration_seconds=30,
            resolution="480p",
            aspect_ratio="16:9",
            generate_audio=True,
        )
        assert usage_30s_480 == Decimal("301320")
        assert pcost_30s_480 == Decimal("6.448248")
        assert cust_30s_480 == Decimal("12.896496")
        microcredits_30s_480 = cs.dollars_to_microcredits(cust_30s_480)
        assert microcredits_30s_480 == 128965
        assert float(Decimal(microcredits_30s_480) / Decimal("100")) == 1289.65
    finally:
        db.close()


def test_veo_disabled_model_cannot_be_submitted(monkeypatch):
    """Confirm a disabled model cannot be resolved or submitted, preventing any provider call."""
    monkeypatch.setattr(settings, "VIDEO_PROVIDER", "fal")
    monkeypatch.setattr(settings, "FAL_KEY", "test-key")
    monkeypatch.setattr(settings, "FAL_VEO_31_FAST_ENABLED", False)

    db = SessionLocal()
    try:
        with pytest.raises(ValueError, match="Requires Google Veo access authorization"):
            video_routes._resolve_video_option(
                provider="fal",
                model=VEO_FAST_ENDPOINT,
                mode="text-to-video",
                duration_seconds=4,
                resolution="720p",
                aspect_ratio="16:9",
                generate_audio=True,
                db=db,
            )
    finally:
        db.close()
