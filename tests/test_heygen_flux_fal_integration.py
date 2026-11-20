import pytest
from decimal import Decimal
from uuid import uuid4

from fastapi.testclient import TestClient

from backend.api.app import app
from backend.api import routes as video_routes
from backend.config import settings
from backend.database.connection import get_db
from backend.database.models import ModelPricingDB, UserCreditAccountDB, UserDB, VideoJobDB
from backend.models.video_job import JobStatus
from backend.providers.fal import FalVideoProvider
from backend.providers.registry import get_model, list_models
from backend.services.pricing_service import PricingService
from backend.services.video_creation_service import VideoCreationService
from backend.worker import VideoWorker


HEYGEN_FAL_MODEL = "heygen/heygen-video/text-to-video"
FLUX_FAL_MODEL = "blackforestlabs/flux-3-max/text-to-video"


@pytest.fixture
def new_models_env(db, monkeypatch):
    monkeypatch.setattr(settings, "FAL_KEY", "test-fal-key")
    monkeypatch.setattr(settings, "VIDEO_MAX_JOB_COST_USD", 5.00)

    user = UserDB(
        id=f"test-new-user-{uuid4().hex[:8]}",
        email=f"test-new-{uuid4().hex[:8]}@example.com",
        password_hash="unused",
    )
    db.add(user)

    # Seed pricing for new Fal models alongside WAN and Ovi
    pricing_records = [
        ModelPricingDB(
            id=f"heygen-video-pricing-{uuid4().hex}",
            provider="fal",
            model=HEYGEN_FAL_MODEL,
            input_type="text",
            output_type="video",
            billing_unit="second",
            billing_quantity=1,
            price_usd_micros=34000,  # $0.034/s -> 5s = $0.17 -> 34.0 credits
            generation_mode="text-to-video",
            source="HeyGen Video Official",
            is_active=True,
        ),
        ModelPricingDB(
            id=f"flux-3-max-pricing-{uuid4().hex}",
            provider="fal",
            model=FLUX_FAL_MODEL,
            input_type="text",
            output_type="video",
            billing_unit="second",
            billing_quantity=1,
            price_usd_micros=170000,  # $0.17/s baseline (720p) -> 5s = $0.85 -> 170.0 credits
            generation_mode="text-to-video",
            pricing_parameters={
                "rates": {
                    "720p": 170000,
                    "1080p": 290000,
                }
            },
            source="FLUX 3 Max Official",
            is_active=True,
        ),
        ModelPricingDB(
            id=f"wan-pricing-{uuid4().hex}",
            provider="fal",
            model="fal-ai/wan-25-preview/text-to-video",
            input_type="text",
            output_type="video",
            billing_unit="second",
            billing_quantity=1,
            price_usd_micros=100000,
            generation_mode="text-to-video",
            pricing_parameters={"rates": {"720p": 100000}},
            source="WAN Pricing",
            is_active=True,
        ),
        ModelPricingDB(
            id=f"ovi-pricing-{uuid4().hex}",
            provider="fal",
            model="fal-ai/ovi",
            input_type="text",
            output_type="video",
            billing_unit="video",
            billing_quantity=1,
            price_usd_micros=200000,
            generation_mode="text-to-video",
            source="Ovi Pricing",
            is_active=True,
        ),
    ]
    db.add_all(pricing_records)
    db.commit()

    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client, db

    app.dependency_overrides.pop(get_db, None)


def test_registry_discovery_and_capability_metadata():
    """1 & 2. Registry discovery and capability options for both models."""
    # HeyGen Video
    heygen_video = get_model("heygen-video")
    assert heygen_video.name == "heygen-video"
    assert heygen_video.provider == "fal"
    assert heygen_video.fal_model_id == HEYGEN_FAL_MODEL
    assert heygen_video.supports_text_to_video is True
    assert heygen_video.supports_image_to_video is False
    assert heygen_video.supports_audio is True
    assert heygen_video.supported_durations == (5, 10, 15)
    assert heygen_video.adapter_config.get("requires_avatar") is False
    assert heygen_video.adapter_config.get("omit_duration") is True

    # FLUX 3 Max
    flux = get_model("flux-3-max")
    assert flux.name == "flux-3-max"
    assert flux.provider == "fal"
    assert flux.fal_model_id == FLUX_FAL_MODEL
    assert flux.supports_text_to_video is True
    assert flux.supports_image_to_video is False
    assert flux.supports_audio is True
    assert flux.supported_durations == (5, 10)
    assert "720p" in flux.supported_resolutions
    assert "1080p" in flux.supported_resolutions


def test_pricing_calculation_and_credit_estimates(new_models_env):
    """3. Pricing calculation and customer credit estimates at 50% target gross margin."""
    _, db = new_models_env
    pricing_service = PricingService(db)

    # HeyGen Video: 5s * $0.034/s = $0.170 cost -> $0.340 customer -> 34.0 credits
    _, cost_5s, val_5s, _ = pricing_service.estimate_request(
        provider="fal",
        model=HEYGEN_FAL_MODEL,
        generation_mode="text-to-video",
        duration_seconds=5,
        resolution=None,
        aspect_ratio=None,
        generate_audio=None,
    )
    assert cost_5s == Decimal("0.17")
    assert val_5s == Decimal("0.34")

    # FLUX 3 Max:
    # 720p for 5s: 5 * $0.17 = $0.85 cost -> $1.70 customer -> 170.0 credits
    _, cost_flux_720, val_flux_720, _ = pricing_service.estimate_request(
        provider="fal",
        model=FLUX_FAL_MODEL,
        generation_mode="text-to-video",
        duration_seconds=5,
        resolution="720p",
        aspect_ratio=None,
        generate_audio=None,
    )
    assert cost_flux_720 == Decimal("0.85")
    assert val_flux_720 == Decimal("1.70")

    # 1080p for 5s: 5 * $0.29 = $1.45 cost -> $2.90 customer -> 290.0 credits
    _, cost_flux_1080, val_flux_1080, _ = pricing_service.estimate_request(
        provider="fal",
        model=FLUX_FAL_MODEL,
        generation_mode="text-to-video",
        duration_seconds=5,
        resolution="1080p",
        aspect_ratio=None,
        generate_audio=None,
    )
    assert cost_flux_1080 == Decimal("1.45")
    assert val_flux_1080 == Decimal("2.90")


def test_request_serialization_does_not_require_avatar_for_heygen_video():
    """4. HeyGen Video request serialization does not trigger the avatar trap."""
    model = get_model("heygen-video")
    provider = FalVideoProvider(model)

    args = provider._build_generation_arguments(
        prompt="A futuristic neon city in the rain.",
        duration_seconds=5,
        generation_settings={"aspect_ratio": "16:9"},
    )
    # Avatar is NOT required
    assert "avatar" not in args
    # Duration is omitted for prompt-driven generation
    assert "duration" not in args
    # Prompt and aspect ratio are included
    assert args["prompt"] == "A futuristic neon city in the rain."
    assert args["aspect_ratio"] == "16:9"


def test_request_serialization_for_flux_3_max():
    """4. FLUX 3 Max request serialization formats duration, resolution, aspect ratio, audio."""
    model = get_model("flux-3-max")
    provider = FalVideoProvider(model)

    args = provider._build_generation_arguments(
        prompt="A sweeping mountain vista at dawn.",
        duration_seconds=10,
        generation_settings={
            "resolution": "1080p",
            "aspect_ratio": "16:9",
            "generate_audio": True,
        },
    )
    assert args["prompt"] == "A sweeping mountain vista at dawn."
    assert args["duration"] == "10"
    assert args["resolution"] == "1080p"
    assert args["aspect_ratio"] == "16:9"
    assert args["generate_audio"] is True


def test_response_parsing_and_video_url_handling():
    """5. Response parsing extracts video URL cleanly from Fal result formats."""
    # Dictionary response
    result_dict = {"video": {"url": "https://fal.media/files/sample_video.mp4"}}
    assert FalVideoProvider._extract_video_url(result_dict) == "https://fal.media/files/sample_video.mp4"

    # Object response with .data
    class FalObjectResponse:
        def __init__(self, data):
            self.data = data

    result_obj = FalObjectResponse({"video": {"url": "https://fal.media/files/sample_video_nested.mp4"}})
    assert FalVideoProvider._extract_video_url(result_obj) == "https://fal.media/files/sample_video_nested.mp4"


def test_customer_selector_visibility_and_cost_ordering(new_models_env):
    """7. Customer options API displays models in ascending cost order in T2V, and excludes them from I2V."""
    client, _ = new_models_env

    # 1. Text to video
    res_t2v = client.get("/api/v1/videos/options?generation_mode=text-to-video&duration_seconds=5&resolution=720p")
    assert res_t2v.status_code == 200
    t2v_names = [m["name"] for m in res_t2v.json()["models"]]
    # Ascending credit cost: HeyGen Video (34 cr) < Ovi (40 cr) < WAN (100 cr) < FLUX 3 Max (170 cr)
    assert "heygen-video" in t2v_names
    assert "ovi" in t2v_names
    assert "wan" in t2v_names
    assert "flux-3-max" in t2v_names
    assert t2v_names.index("heygen-video") < t2v_names.index("ovi") < t2v_names.index("wan") < t2v_names.index("flux-3-max")

    # 2. Image to video
    res_i2v = client.get("/api/v1/videos/options?generation_mode=image-to-video")
    assert res_i2v.status_code == 200
    i2v_names = [m["name"] for m in res_i2v.json()["models"]]
    assert "heygen-video" not in i2v_names
    assert "flux-3-max" not in i2v_names


@pytest.mark.parametrize("model_key", ["heygen-video", "flux-3-max"])
def test_mock_worker_processing_for_new_models(new_models_env, monkeypatch, model_key):
    """6. Mock worker processing, credit deduction, output validation, and completion."""
    client, db = new_models_env
    monkeypatch.setattr(settings, "VIDEO_PROVIDER", "mock")

    user = db.query(UserDB).first()
    credit_account = db.query(UserCreditAccountDB).filter_by(user_id=user.id).first()
    if not credit_account:
        credit_account = UserCreditAccountDB(user_id=user.id, balance_microcredits=10000000)
        db.add(credit_account)
    else:
        credit_account.balance_microcredits = 10000000
    db.commit()

    model = get_model(model_key)
    res = model.supported_resolutions[0] if model.supported_resolutions else None
    aspect = model.supported_aspect_ratios[0] if model.supported_aspect_ratios else None

    gen_settings, opt = video_routes._resolve_video_option(
        provider="fal",
        model=model.fal_model_id,
        mode="text-to-video",
        duration_seconds=5,
        resolution=res,
        aspect_ratio=aspect,
        generate_audio=True if model.supports_audio else False,
        db=db,
    )

    vcs = VideoCreationService(db)
    job, customer_value, charged_micros = vcs.create_video_job(
        user_id=user.id,
        prompt="A test video.",
        provider="fal",
        model=opt.model,
        duration_seconds=5,
        generation_mode="text-to-video",
        generation_settings=gen_settings,
    )

    assert job.status == "queued"
    assert charged_micros > 0
    assert job.estimated_cost_usd_micros > 0

    worker = VideoWorker(db_factory=lambda: db)
    completed = worker.process(job.id)
    assert str(completed.status).lower() in ("completed", "jobstatus.completed")
    assert completed.output_path is not None
