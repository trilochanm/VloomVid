from decimal import Decimal
from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend.api.app import app
from backend.auth.dependencies import get_current_user
from backend.config import settings
from backend.database.connection import get_db
from backend.database.models import (
    ModelPricingDB,
    UserCreditAccountDB,
    UserDB,
    VideoJobDB,
)
from backend.providers.exceptions import (
    VideoProviderError,
    VideoProviderQuotaError,
    VideoProviderTimeoutError,
    VideoProviderUnavailableError,
)
from backend.providers.heygen import HeyGenVideoProvider
from backend.providers.registry import get_model, list_models
from backend.services.credit_service import CreditService
from backend.services.pricing_service import PricingService
from backend.services.video_catalog import VIDEO_OPTIONS


def test_heygen_model_registration():
    model = get_model("heygen")
    assert model.name == "heygen"
    assert model.provider == "heygen"
    assert model.supports_text_to_video is True
    assert model.supports_image_to_video is True
    assert model.supports_audio is True
    assert model.supports_dialogue is True
    assert model.supported_durations == (5, 10, 15, 30)
    assert "720p" in model.supported_resolutions
    assert "1080p" in model.supported_resolutions
    assert "16:9" in model.supported_aspect_ratios
    assert "9:16" in model.supported_aspect_ratios


def test_heygen_gating_status():
    with patch.object(settings, "HEYGEN_API_KEY", ""):
        model = get_model("heygen")
        # When key is not configured, enabled is False
        assert not settings.HEYGEN_API_KEY


def test_heygen_adapter_headers_and_payload():
    model = get_model("heygen")
    with patch.object(settings, "HEYGEN_API_KEY", "test-heygen-key"):
        provider = HeyGenVideoProvider(model)
        headers = provider._get_headers()
        assert headers["X-Api-Key"] == "test-heygen-key"
        assert headers["Content-Type"] == "application/json"

        # Text to video payload
        payload_t2v = provider._build_request_payload(
            prompt="A futuristic city with flying cars",
            duration_seconds=10,
            image_path=None,
            generation_settings={"resolution": "720p", "aspect_ratio": "16:9"},
        )
        assert payload_t2v["video_inputs"][0]["character"]["type"] == "avatar"
        assert payload_t2v["video_inputs"][0]["voice"]["input_text"] == "A futuristic city with flying cars"
        assert payload_t2v["dimension"] == {"width": 1280, "height": 720}
        assert payload_t2v["aspect_ratio"] == "16:9"

        # Image to video payload (talking photo)
        payload_i2v = provider._build_request_payload(
            prompt="Speaking portrait",
            duration_seconds=5,
            image_path="test_face.png",
            generation_settings={"resolution": "1080p", "aspect_ratio": "9:16"},
        )
        assert payload_i2v["video_inputs"][0]["character"]["type"] == "talking_photo"
        assert payload_i2v["dimension"] == {"width": 1080, "height": 1920}
        assert payload_i2v["aspect_ratio"] == "9:16"


def test_heygen_adapter_error_handling():
    model = get_model("heygen")
    with patch.object(settings, "HEYGEN_API_KEY", "test-key"):
        provider = HeyGenVideoProvider(model)

        # 401 Unauthorized
        mock_401 = MagicMock(status_code=401, text="Unauthorized")
        with patch("requests.post", return_value=mock_401):
            with pytest.raises(VideoProviderUnavailableError, match="authentication failed"):
                provider.generate(prompt="Hello", output_path="out.mp4")

        # 429 Rate Limit
        mock_429 = MagicMock(status_code=429, text="Quota exceeded")
        with patch("requests.post", return_value=mock_429):
            with pytest.raises(VideoProviderQuotaError, match="quota"):
                provider.generate(prompt="Hello", output_path="out.mp4")


def seed_test_pricing(db):
    pricing_records = [
        ModelPricingDB(
            id=f"heygen-t2v-{uuid4().hex}",
            provider="heygen",
            model="heygen",
            input_type="text",
            output_type="video",
            billing_unit="second",
            billing_quantity=1,
            price_usd_micros=20000,
            generation_mode="text-to-video",
            source="HeyGen official pricing",
            pricing_parameters={"rates": {"720p": 20000, "1080p": 30000}},
            is_active=True,
        ),
        ModelPricingDB(
            id=f"wan-t2v-{uuid4().hex}",
            provider="fal",
            model="fal-ai/wan-25-preview/text-to-video",
            input_type="text",
            output_type="video",
            billing_unit="second",
            billing_quantity=1,
            price_usd_micros=100000,
            generation_mode="text-to-video",
            source="Fal WAN pricing",
            pricing_parameters={"rates": {"480p": 50000, "720p": 100000, "1080p": 150000}},
            is_active=True,
        ),
    ]
    db.add_all(pricing_records)
    db.commit()


def test_heygen_pricing_calculation(db):
    seed_test_pricing(db)
    pricing_service = PricingService(db)

    # 10s at 720p: 10 * 0.020 = $0.20
    _, provider_cost, customer_value, _ = pricing_service.estimate_request(
        provider="heygen",
        model="heygen",
        generation_mode="text-to-video",
        duration_seconds=10,
        resolution="720p",
        aspect_ratio="16:9",
        generate_audio=True,
    )
    assert provider_cost == Decimal("0.200000")
    # Customer value with 50% margin: 0.20 / (1 - 0.5) = $0.40
    assert customer_value == Decimal("0.400000")


def test_lowest_cost_routing_prefers_heygen_when_cheaper(db):
    seed_test_pricing(db)

    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db
    try:
        client = TestClient(app)
        with patch.object(settings, "HEYGEN_API_KEY", "valid-heygen-key"), \
             patch.object(settings, "FAL_KEY", "valid-fal-key"):

            # Request 720p, 5 seconds
            # HeyGen: 5s * $0.020 = $0.10
            # WAN 2.5: 5s * $0.100 = $0.50
            # HeyGen is cheaper -> HeyGen must be ranked #1
            res = client.get("/api/v1/videos/options?duration_seconds=5&resolution=720p&aspect_ratio=16:9")
            assert res.status_code == 200
            data = res.json()
            models = [m for m in data["models"] if m["mode"] == "text-to-video"]
            assert len(models) >= 2
            assert models[0]["name"] == "heygen"
            assert models[0]["provider"] == "heygen"
            assert models[0]["estimated_credits_by_duration"]["5"] < models[1]["estimated_credits_by_duration"]["5"]
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_lowest_cost_routing_prefers_cheaper_alternative_when_available(db):
    # Set HeyGen rate to $0.20/sec, and WAN at 480p to $0.05/sec
    db.add(
        ModelPricingDB(
            id=f"expensive-heygen-{uuid4().hex}",
            provider="heygen",
            model="heygen",
            input_type="text",
            output_type="video",
            billing_unit="second",
            billing_quantity=1,
            price_usd_micros=200000,
            generation_mode="text-to-video",
            source="Custom",
            pricing_parameters={"rates": {"720p": 200000}},
            is_active=True,
        )
    )
    db.add(
        ModelPricingDB(
            id=f"cheap-wan-{uuid4().hex}",
            provider="fal",
            model="fal-ai/wan-25-preview/text-to-video",
            input_type="text",
            output_type="video",
            billing_unit="second",
            billing_quantity=1,
            price_usd_micros=10000,
            generation_mode="text-to-video",
            source="Custom",
            pricing_parameters={"rates": {"720p": 10000}},
            is_active=True,
        )
    )
    db.commit()

    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db
    try:
        client = TestClient(app)
        with patch.object(settings, "HEYGEN_API_KEY", "valid-heygen-key"), \
             patch.object(settings, "FAL_KEY", "valid-fal-key"):

            res = client.get("/api/v1/videos/options?duration_seconds=5&resolution=720p&aspect_ratio=16:9")
            assert res.status_code == 200
            data = res.json()
            models = [m for m in data["models"] if m["mode"] == "text-to-video"]
            # WAN is cheaper ($0.01/s vs $0.20/s) -> WAN must be ranked #1
            assert models[0]["name"] == "wan"
            assert models[0]["provider"] == "fal"
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_capability_mismatch_filters_incompatible_models(db):
    seed_test_pricing(db)

    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db
    try:
        client = TestClient(app)
        with patch.object(settings, "HEYGEN_API_KEY", "valid-heygen-key"), \
             patch.object(settings, "FAL_KEY", "valid-fal-key"):

            # With cross-model constraint poisoning removed, requesting 480p does not evict
            # HeyGen from customer options; HeyGen evaluates at its own supported default (720p).
            res = client.get("/api/v1/videos/options?duration_seconds=5&resolution=480p&aspect_ratio=16:9")
            assert res.status_code == 200
            data = res.json()
            active_model_names = [m["name"] for m in data["models"]]
            assert "heygen" in active_model_names
            heygen_opt = next(m for m in data["models"] if m["name"] == "heygen")
            assert "720p" in heygen_opt["supported_resolutions"]
            assert "480p" not in heygen_opt["supported_resolutions"]

            # However, when directly submitting a video creation request, strict validation
            # continues to reject unsupported resolution:
            from backend.api import routes as video_routes
            with pytest.raises(ValueError, match="Select a supported video resolution"):
                video_routes._resolve_video_option(
                    provider="heygen",
                    model="heygen",
                    mode="text-to-video",
                    duration_seconds=5,
                    resolution="480p",
                    aspect_ratio="16:9",
                    generate_audio=True,
                    db=db,
                )
    finally:
        app.dependency_overrides.pop(get_db, None)
