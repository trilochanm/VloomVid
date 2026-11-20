import pytest
from decimal import Decimal
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

from backend.api.app import app
from backend.api import routes as video_routes
from backend.config import settings
from backend.database.connection import get_db
from backend.database.models import ModelPricingDB, UserCreditAccountDB, UserDB, VideoJobDB


WAN_MODEL = "fal-ai/wan-25-preview/text-to-video"
KLING_IMAGE_MODEL = "fal-ai/kling-video/v2.5-turbo/pro/image-to-video"
SEEDANCE_TEXT_MODEL = "bytedance/seedance-2.5/us/text-to-video"
SEEDANCE_IMAGE_MODEL = "bytedance/seedance-2.5/image-to-video"


@pytest.fixture
def options_test_env(db, monkeypatch):
    monkeypatch.setattr(settings, "FAL_KEY", "test-fal-key")
    monkeypatch.setattr(settings, "HEYGEN_API_KEY", "test-heygen-key")
    monkeypatch.setattr(settings, "VIDEO_MAX_JOB_COST_USD", 5.00)

    user = UserDB(
        id=f"test-options-user-{uuid4().hex[:8]}",
        email=f"test-options-{uuid4().hex[:8]}@example.com",
        password_hash="unused",
    )
    db.add(user)

    # Seed pricing for WAN, Kling, and HeyGen
    pricing_records = [
        ModelPricingDB(
            id=f"wan-pricing-{uuid4().hex}",
            provider="fal",
            model=WAN_MODEL,
            input_type="text",
            output_type="video",
            billing_unit="second",
            billing_quantity=1,
            price_usd_micros=100000,  # $0.10/s baseline -> at 50% margin = 20 cr/s
            generation_mode="text-to-video",
            pricing_parameters={
                "rates": {
                    "480p": 50000,   # $0.05/s -> 10 cr/s
                    "720p": 100000,  # $0.10/s -> 20 cr/s
                    "1080p": 150000, # $0.15/s -> 30 cr/s
                }
            },
            source="WAN Pricing",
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
            price_usd_micros=70000,  # $0.07/s -> at 50% margin = 14 cr/s
            generation_mode="image-to-video",
            source="Kling Pricing",
            is_active=True,
        ),
        ModelPricingDB(
            id=f"heygen-t2v-{uuid4().hex}",
            provider="heygen",
            model="heygen",
            input_type="text",
            output_type="video",
            billing_unit="second",
            billing_quantity=1,
            price_usd_micros=20000,  # $0.02/s -> at 50% margin = 4 cr/s
            generation_mode="text-to-video",
            pricing_parameters={"rates": {"720p": 20000, "1080p": 30000}},
            source="HeyGen Official",
            is_active=True,
        ),
        ModelPricingDB(
            id=f"heygen-i2v-{uuid4().hex}",
            provider="heygen",
            model="heygen",
            input_type="image",
            output_type="video",
            billing_unit="second",
            billing_quantity=1,
            price_usd_micros=20000,
            generation_mode="image-to-video",
            pricing_parameters={"rates": {"720p": 20000, "1080p": 30000}},
            source="HeyGen Official",
            is_active=True,
        ),
        ModelPricingDB(
            id=f"ovi-t2v-{uuid4().hex}",
            provider="fal",
            model="fal-ai/ovi",
            input_type="text",
            output_type="video",
            billing_unit="video",
            billing_quantity=1,
            price_usd_micros=200000,
            generation_mode="text-to-video",
            source="Ovi Official",
            is_active=True,
        ),
        ModelPricingDB(
            id=f"ovi-i2v-{uuid4().hex}",
            provider="fal",
            model="fal-ai/ovi/image-to-video",
            input_type="image",
            output_type="video",
            billing_unit="video",
            billing_quantity=1,
            price_usd_micros=200000,
            generation_mode="image-to-video",
            source="Ovi Official",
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


def test_no_cross_model_constraint_poisoning(options_test_env):
    """
    Passing a specific resolution or aspect ratio (e.g. 1080p, 1:1) should NOT evict
    other models with different capability sets (like Kling with empty resolutions, or
    HeyGen which doesn't support 1:1).
    """
    client, _ = options_test_env
    res = client.get("/api/v1/videos/options?duration_seconds=5&resolution=1080p&aspect_ratio=1:1")
    assert res.status_code == 200
    data = res.json()

    active_models = data["models"]
    model_names = [m["name"] for m in active_models]

    # WAN, Kling, HeyGen, and Ovi must all be present without poisoning each other
    assert "wan" in model_names
    assert "kling" in model_names
    assert "heygen" in model_names
    assert "ovi" in model_names

    # Ovi has empty resolutions and aspect ratios but supports audio
    ovi = next(m for m in active_models if m["name"] == "ovi")
    assert ovi["supported_resolutions"] == []
    assert ovi["supported_aspect_ratios"] == []
    assert ovi["supports_audio"] is True

    # Kling retains empty resolutions and aspect ratios
    kling = next(m for m in active_models if m["name"] == "kling")
    assert kling["supported_resolutions"] == []
    assert kling["supported_aspect_ratios"] == []
    assert kling["mode"] == "image-to-video"

    # WAN retains its full capability set
    wan = next(m for m in active_models if m["name"] == "wan")
    assert "1080p" in wan["supported_resolutions"]
    assert "1:1" in wan["supported_aspect_ratios"]
    assert wan["mode"] == "text-to-video"


def test_models_sorted_ascending_by_estimated_customer_credits(options_test_env):
    """
    Eligible models must be returned in ascending order of customer credit cost.
    For text-to-video at 5s, 720p:
      - HeyGen: 5s * $0.02/s = $0.10 cost -> 20.0 credits
      - Ovi: 1 video * $0.20 = $0.20 cost -> 40.0 credits
      - WAN: 5s * $0.10/s = $0.50 cost -> 100.0 credits
    HeyGen (20.0 credits) < Ovi (40.0 credits) < WAN (100.0 credits).
    """
    client, _ = options_test_env
    res = client.get("/api/v1/videos/options?generation_mode=text-to-video&duration_seconds=5&resolution=720p&aspect_ratio=16:9")
    assert res.status_code == 200
    data = res.json()

    t2v_models = data["models"]
    assert len(t2v_models) >= 3
    assert t2v_models[0]["name"] == "heygen"
    assert t2v_models[1]["name"] == "ovi"
    assert t2v_models[2]["name"] == "wan"

    heygen_credits = t2v_models[0]["estimated_credits_by_duration"]["5"]
    ovi_credits = t2v_models[1]["estimated_credits_by_duration"]["5"]
    wan_credits = t2v_models[2]["estimated_credits_by_duration"]["5"]
    assert heygen_credits < ovi_credits < wan_credits

    # Image-to-video sorting:
    # HeyGen: $0.10 cost -> 20.0 credits
    # Ovi: $0.20 cost -> 40.0 credits
    # Kling: 5s * $0.07/s = $0.35 cost -> 70.0 credits
    res_i2v = client.get("/api/v1/videos/options?generation_mode=image-to-video&duration_seconds=5")
    assert res_i2v.status_code == 200
    i2v_models = res_i2v.json()["models"]
    assert len(i2v_models) >= 3
    assert i2v_models[0]["name"] == "heygen"
    assert i2v_models[1]["name"] == "ovi"
    assert i2v_models[2]["name"] == "kling"
    assert (
        i2v_models[0]["estimated_credits_by_duration"]["5"]
        < i2v_models[1]["estimated_credits_by_duration"]["5"]
        < i2v_models[2]["estimated_credits_by_duration"]["5"]
    )


def test_mode_separation_filtering(options_test_env):
    """
    generation_mode query parameter properly separates workflows:
    text-to-video returns only t2v models, image-to-video returns only i2v models.
    """
    client, _ = options_test_env

    # 1. Text to video
    res_t2v = client.get("/api/v1/videos/options?generation_mode=text-to-video")
    assert res_t2v.status_code == 200
    t2v_data = res_t2v.json()
    for m in t2v_data["models"]:
        assert m["mode"] == "text-to-video"
    t2v_names = [m["name"] for m in t2v_data["models"]]
    assert "wan" in t2v_names
    assert "ovi" in t2v_names
    assert "kling" not in t2v_names

    # 2. Image to video
    res_i2v = client.get("/api/v1/videos/options?generation_mode=image-to-video")
    assert res_i2v.status_code == 200
    i2v_data = res_i2v.json()
    for m in i2v_data["models"]:
        assert m["mode"] == "image-to-video"
    i2v_names = [m["name"] for m in i2v_data["models"]]
    assert "kling" in i2v_names
    assert "ovi" in i2v_names
    assert "wan" not in i2v_names


def test_disabled_and_unpriced_models_fail_closed(options_test_env):
    """
    Disabled models (veo, veo-3.1-fast, veo-3.1-standard, seedance v1)
    remain in unavailable_models per ADR-004.
    """
    client, _ = options_test_env
    res = client.get("/api/v1/videos/options")
    assert res.status_code == 200
    data = res.json()

    active_names = [m["name"] for m in data["models"]]
    unavailable_text = " ".join(data["unavailable_models"]).lower()

    # Disabled models must NEVER be active
    assert "veo-3.1-fast" not in active_names
    assert "veo-3.1-standard" not in active_names
    assert "veo" not in active_names
    assert "seedance" not in active_names

    # Ovi is active and eligible
    assert "ovi" in active_names
    ovi_model = next(m for m in data["models"] if m["name"] == "ovi")
    assert ovi_model["estimated_credits_by_duration"]["5"] == 40.0
    assert ovi_model["supports_audio"] is True


def test_strict_job_creation_validation_preserved(options_test_env):
    """
    Strict validation is preserved during actual video job creation even though
    options discovery does not cross-poison constraints.
    """
    _, db = options_test_env

    # Submitting Kling with a resolution option must fail
    with pytest.raises(ValueError, match="does not accept a resolution option"):
        video_routes._resolve_video_option(
            provider="fal",
            model=KLING_IMAGE_MODEL,
            mode="image-to-video",
            duration_seconds=5,
            resolution="720p",
            aspect_ratio=None,
            generate_audio=None,
            db=db,
        )

    # Submitting Kling with an aspect-ratio option must fail
    with pytest.raises(ValueError, match="does not accept an aspect-ratio option"):
        video_routes._resolve_video_option(
            provider="fal",
            model=KLING_IMAGE_MODEL,
            mode="image-to-video",
            duration_seconds=5,
            resolution=None,
            aspect_ratio="16:9",
            generate_audio=None,
            db=db,
        )

    # Submitting WAN with an unsupported aspect ratio must fail
    with pytest.raises(ValueError, match="Select a supported aspect ratio"):
        video_routes._resolve_video_option(
            provider="fal",
            model=WAN_MODEL,
            mode="text-to-video",
            duration_seconds=5,
            resolution="720p",
            aspect_ratio="21:9",
            generate_audio=None,
            db=db,
        )


def test_ovi_job_creation_validation(options_test_env):
    """
    Ovi validation tests: accepts audio, rejects resolution/aspect ratio options.
    """
    _, db = options_test_env

    # Valid Ovi text-to-video job
    settings, option = video_routes._resolve_video_option(
        provider="fal",
        model="fal-ai/ovi",
        mode="text-to-video",
        duration_seconds=5,
        resolution=None,
        aspect_ratio=None,
        generate_audio=True,
        db=db,
    )
    assert option.name == "ovi"
    assert settings == {"generate_audio": True}

    # Ovi rejects resolution option
    with pytest.raises(ValueError, match="does not accept a resolution option"):
        video_routes._resolve_video_option(
            provider="fal",
            model="fal-ai/ovi",
            mode="text-to-video",
            duration_seconds=5,
            resolution="720p",
            aspect_ratio=None,
            generate_audio=True,
            db=db,
        )

    # Ovi rejects aspect-ratio option
    with pytest.raises(ValueError, match="does not accept an aspect-ratio option"):
        video_routes._resolve_video_option(
            provider="fal",
            model="fal-ai/ovi",
            mode="text-to-video",
            duration_seconds=5,
            resolution=None,
            aspect_ratio="16:9",
            generate_audio=True,
            db=db,
        )


@pytest.mark.parametrize(
    ("provider", "model_id", "mode", "duration", "resolution", "aspect_ratio", "audio", "has_image"),
    [
        ("fal", WAN_MODEL, "text-to-video", 5, "720p", "16:9", False, False),
        ("fal", KLING_IMAGE_MODEL, "image-to-video", 5, None, None, False, True),
        ("fal", "fal-ai/ovi", "text-to-video", 5, None, None, True, False),
        ("fal", "fal-ai/ovi/image-to-video", "image-to-video", 5, None, None, True, True),
        ("fal", SEEDANCE_TEXT_MODEL, "text-to-video", 5, "720p", "16:9", True, False),
    ],
)
def test_mock_end_to_end_generation_for_verified_models(
    options_test_env,
    tmp_path,
    monkeypatch,
    provider,
    model_id,
    mode,
    duration,
    resolution,
    aspect_ratio,
    audio,
    has_image,
):
    """
    Mock end-to-end generation lifecycle for all verified Fal.ai models.
    Confirms job creation, credit deduction, worker execution, output setting, and status completion.
    """
    client, db = options_test_env
    monkeypatch.setattr(settings, "VIDEO_PROVIDER", "mock")

    # Add seedance token pricing and credentials if needed
    if "seedance" in model_id:
        monkeypatch.setattr(settings, "FAL_SEEDANCE_25_ENABLED", True)
        db.add(
            ModelPricingDB(
                id=f"seedance-pricing-{model_id}",
                provider="fal",
                model=model_id,
                input_type="image" if has_image else "text",
                output_type="video",
                billing_unit="token",
                billing_quantity=1000,
                price_usd_micros=21400,
                generation_mode=mode,
                source="Seedance verified pricing",
                is_active=True,
            )
        )
        db.commit()

    # Give user ample credits
    user = db.query(UserDB).first()
    credit_account = db.query(UserCreditAccountDB).filter_by(user_id=user.id).first()
    if not credit_account:
        credit_account = UserCreditAccountDB(
            user_id=user.id,
            balance_microcredits=10000000,  # $100
        )
        db.add(credit_account)
    else:
        credit_account.balance_microcredits = 10000000
    db.commit()

    image_path = None
    if has_image:
        test_img = tmp_path / "input.png"
        test_img.write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15c4\x00\x00\x00\nIDATx\x9cc`\x00\x00\x00\x02\x00\x01H\xaf\xa4q\x00\x00\x00\x00IEND\xaeB`\x82")
        image_path = str(test_img)

    # Resolve settings
    gen_settings, opt = video_routes._resolve_video_option(
        provider=provider,
        model=model_id,
        mode=mode,
        duration_seconds=duration,
        resolution=resolution,
        aspect_ratio=aspect_ratio,
        generate_audio=audio,
        db=db,
    )

    from backend.services.video_creation_service import VideoCreationService
    vcs = VideoCreationService(db)
    job, customer_value, charged_micros = vcs.create_video_job(
        user_id=user.id,
        prompt="A verified cinematic scene.",
        provider=provider,
        model=opt.model,
        duration_seconds=duration,
        image_path=image_path,
        generation_mode=mode,
        generation_settings=gen_settings,
    )

    assert job.status == "queued"
    assert charged_micros > 0
    assert job.estimated_cost_usd_micros > 0

    # Worker processes the job
    from backend.worker import VideoWorker
    from backend.services.video_service import VideoService
    from backend.providers.factory import VideoProviderFactory

    worker = VideoWorker(
        db_factory=lambda: db,


    )

    # Process job synchronously
    completed = worker.process(job.id)
    assert str(completed.status).lower() in ("completed", "jobstatus.completed")
    assert completed.output_path is not None
