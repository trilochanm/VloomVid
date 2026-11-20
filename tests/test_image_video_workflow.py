from dataclasses import replace
from pathlib import Path
import subprocess

import pytest
from fastapi.testclient import TestClient

from backend.api.app import app
from backend.auth.dependencies import get_current_user
from backend.config import settings
from backend.database.connection import get_db
from backend.database.models import (
    CreditLedgerEntryDB,
    ModelPricingDB,
    UserDB,
    VideoJobDB,
)
from backend.database.repository import ModelPricingRepository
from backend.providers.fal import FalVideoProvider
from backend.providers.huggingface import HuggingFaceVideoProvider
from backend.providers.exceptions import VideoProviderQuotaError
from backend.providers.registry import get_model
from backend.services.credit_service import CreditService
from backend.services.video_catalog import VIDEO_OPTIONS
from backend.services.video_service import VideoService
from backend.worker import VideoWorker, _model_for_job


PNG_IMAGE = (
    b"\x89PNG\r\n\x1a\n"
    b"\x00\x00\x00\rIHDR\x00\x00\x00\x01"
    b"\x00\x00\x00\x01\x08\x06\x00\x00\x00"
)
WAN_MODEL = "fal-ai/wan-25-preview/text-to-video"
KLING_IMAGE_MODEL = "fal-ai/kling-video/v2.5-turbo/pro/image-to-video"
PRODUCTION_FAL_JOB_IDS = {
    "97a006a9-cbe7-4a69-98ef-c602905449f7",
    "81a73e8a-cec7-47d6-a30f-5a4fbaa6ab19",
}


@pytest.fixture
def client(db, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "OUTPUT_DIR", str(tmp_path))
    monkeypatch.setattr(settings, "FAL_KEY", "test-key")
    user = UserDB(
        id="image-video-test-user",
        email="image-video@example.com",
        password_hash="not-used-by-test",
    )
    db.add(user)
    db.add_all(
        [
            ModelPricingDB(
                id="workflow-wan-pricing",
                provider="fal",
                model=WAN_MODEL,
                input_type="text",
                output_type="video",
                billing_unit="second",
                billing_quantity=1,
                price_usd_micros=50000,
                pricing_parameters={
                    "rates": {
                        "480p": 50000,
                        "720p": 100000,
                        "1080p": 150000,
                    },
                },
                is_active=True,
            ),
            ModelPricingDB(
                id="workflow-kling-image-pricing",
                provider="fal",
                model=KLING_IMAGE_MODEL,
                input_type="image",
                output_type="video",
                billing_unit="second",
                billing_quantity=1,
                price_usd_micros=70000,
                generation_mode="image-to-video",
                is_active=True,
            ),
        ]
    )
    CreditService(db).grant_credits(
        user_id=user.id,
        amount_microcredits=20000,
        entry_type="subscription",
        reference_id="image-video-test-credit",
    )
    db.commit()
    user_id = user.id

    def override_db():
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_user] = lambda: db.get(
        UserDB, user_id
    )
    with TestClient(app) as test_client:
        yield test_client, db, tmp_path
    app.dependency_overrides.clear()


def test_video_options_reflect_active_pricing(client):
    test_client, _, _ = client

    response = test_client.get("/api/v1/videos/options")

    assert response.status_code == 200
    options = response.json()["models"]
    text = next(item for item in options if item["mode"] == "text-to-video")
    image = next(item for item in options if item["mode"] == "image-to-video")
    assert text["model"] == WAN_MODEL
    assert text["durations_seconds"] == [5, 10]
    assert text["estimated_credits_by_duration"] == {"5": 100, "10": 200}
    assert "estimated_cost_usd_by_duration" not in text
    assert "pricing_source" not in text
    assert text["supported_resolutions"] == ["480p", "720p", "1080p"]
    assert text["supported_aspect_ratios"] == ["16:9", "9:16", "1:1"]
    assert image["model"] == KLING_IMAGE_MODEL
    assert image["durations_seconds"] == [5, 10]
    assert image["supports_audio"] is False
    assert image["estimated_credits_by_duration"] == {"5": 70, "10": 140}
    assert "estimated_cost_usd_by_duration" not in image
    assert "pricing_source" not in image


def test_video_options_disable_fal_models_without_backend_key(client, monkeypatch):
    test_client, _, _ = client
    monkeypatch.setattr(settings, "FAL_KEY", "")

    response = test_client.get("/api/v1/videos/options")

    assert response.status_code == 200
    assert response.json()["models"] == []
    assert any("FAL_KEY is not configured" in reason
               for reason in response.json()["unavailable_models"])


def test_mock_mode_exposes_priced_options_without_provider_credentials(
    client, monkeypatch
):
    test_client, _, _ = client
    monkeypatch.setattr(settings, "FAL_KEY", "")
    monkeypatch.setattr(settings, "VIDEO_PROVIDER", "mock")

    response = test_client.get("/api/v1/videos/options")

    assert response.status_code == 200
    assert {option["model"] for option in response.json()["models"]} == {
        WAN_MODEL,
        KLING_IMAGE_MODEL,
    }


def test_image_video_upload_creates_billed_owned_job(client):
    test_client, db, tmp_path = client

    response = test_client.post(
        "/api/v1/videos/image-to-video",
        data={
            "prompt": "Move the camera slowly toward the subject.",
            "provider": "fal",
            "model": KLING_IMAGE_MODEL,
            "duration_seconds": "5",
        },
        files={"image": ("source.png", PNG_IMAGE, "image/png")},
    )

    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["status"] == "queued"
    assert payload["charged_credits"] == 70
    job = db.get(VideoJobDB, payload["job_id"])
    assert job is not None
    assert job.user_id == "image-video-test-user"
    assert Path(job.image_path).is_file()
    assert job.model == KLING_IMAGE_MODEL
    assert CreditService(db).get_balance(job.user_id) == 13000


def test_worker_uses_and_removes_uploaded_image_after_completion(
    client, monkeypatch
):
    test_client, db, tmp_path = client
    monkeypatch.setattr(settings, "VIDEO_PROVIDER", "mock")
    monkeypatch.setattr(settings, "FAL_KEY", "")
    assert all(db.get(VideoJobDB, job_id) is None
               for job_id in PRODUCTION_FAL_JOB_IDS)
    response = test_client.post(
        "/api/v1/videos/image-to-video",
        data={
            "prompt": "Move the camera slowly toward the subject.",
            "provider": "fal",
            "model": KLING_IMAGE_MODEL,
            "duration_seconds": "5",
        },
        files={"image": ("source.png", PNG_IMAGE, "image/png")},
    )
    assert response.status_code == 200
    job_id = response.json()["job_id"]
    job = db.get(VideoJobDB, job_id)
    assert job is not None
    image_path = Path(job.image_path)
    generated_video = tmp_path / "generated.mp4"
    generated_video.write_bytes(b"generated video")

    def local_ffmpeg(command, **kwargs):
        Path(command[-1]).write_bytes(b"generated video")
        return subprocess.CompletedProcess(command, 0, "", "")

    def fail_if_external_provider_called(*args, **kwargs):
        raise AssertionError("An external inference provider was invoked.")

    monkeypatch.setattr("backend.providers.mock.subprocess.run", local_ffmpeg)
    monkeypatch.setattr(
        FalVideoProvider, "generate", fail_if_external_provider_called
    )
    monkeypatch.setattr(
        HuggingFaceVideoProvider, "generate", fail_if_external_provider_called
    )

    worker = VideoWorker(
        db=db,
        video_service=VideoService(),
    )
    result = worker.process_next()

    assert result is not None
    assert result.id == job_id
    assert result.status.value == "completed"
    assert Path(result.output_path).read_bytes() == b"generated video"
    assert not image_path.exists()
    status_response = test_client.get(f"/api/v1/videos/{job_id}")
    assert status_response.status_code == 200
    status = status_response.json()
    assert status["status"] == "completed"
    assert Path(status["output_path"]).read_bytes() == b"generated video"
    assert all(db.get(VideoJobDB, production_id) is None
               for production_id in PRODUCTION_FAL_JOB_IDS)
    assert "estimated_cost_usd" not in status
    assert "actual_cost_usd" not in status
    assert "provider_usage_quantity" not in status
    assert "provider_usage_unit" not in status
    assert db.get(VideoJobDB, job_id).estimated_cost_usd_micros == 350_000
    download_response = test_client.get(
        f"/api/v1/videos/{job_id}/download"
    )
    assert download_response.status_code == 200
    assert download_response.content == b"generated video"


def test_image_video_provider_failure_is_returned_and_refunded(
    client, monkeypatch
):
    test_client, db, _ = client
    monkeypatch.setattr(settings, "VIDEO_PROVIDER", "mock")
    response = test_client.post(
        "/api/v1/videos/image-to-video",
        data={
            "prompt": "Move the camera slowly toward the subject.",
            "provider": "fal",
            "model": KLING_IMAGE_MODEL,
            "duration_seconds": "5",
        },
        files={"image": ("source.png", PNG_IMAGE, "image/png")},
    )
    assert response.status_code == 200
    job_id = response.json()["job_id"]
    job = db.get(VideoJobDB, job_id)
    assert job is not None
    image_path = Path(job.image_path)

    class FailingMockImageVideoService:
        def __init__(self):
            self.attempts = 0

        def generate(self, prompt, *, model, duration_seconds, image_path):
            self.attempts += 1
            raise VideoProviderQuotaError("Mock provider quota exhausted.")

    def fail_if_external_provider_called(*args, **kwargs):
        raise AssertionError("An external inference provider was invoked.")

    monkeypatch.setattr(
        FalVideoProvider, "generate", fail_if_external_provider_called
    )
    monkeypatch.setattr(
        HuggingFaceVideoProvider, "generate", fail_if_external_provider_called
    )
    service = FailingMockImageVideoService()
    result = VideoWorker(
        db=db,
        video_service=service,
        max_retries=2,
        retry_delay=0,
    ).process_next()

    assert result is not None
    assert result.id == job_id
    assert result.status.value == "failed"
    assert service.attempts == 1
    assert not image_path.exists()
    status_response = test_client.get(f"/api/v1/videos/{job_id}")
    assert status_response.status_code == 200
    assert status_response.json()["status"] == "failed"
    assert "quota exhausted" in status_response.json()["error"].lower()
    assert CreditService(db).get_balance("image-video-test-user") == 20000


def test_image_video_rejects_invalid_image_without_creating_job(client):
    test_client, db, _ = client

    response = test_client.post(
        "/api/v1/videos/image-to-video",
        data={
            "prompt": "Move the camera slowly.",
            "provider": "fal",
            "model": KLING_IMAGE_MODEL,
            "duration_seconds": "5",
        },
        files={"image": ("source.png", b"not an image", "image/png")},
    )

    assert response.status_code == 415
    assert db.query(VideoJobDB).count() == 0
    assert CreditService(db).get_balance("image-video-test-user") == 20000


def test_text_video_rejects_invalid_prompt_and_model_options(client):
    test_client, db, _ = client
    valid_payload = {
        "prompt": "A valid test prompt.",
        "provider": "fal",
        "model": WAN_MODEL,
        "duration_seconds": 5,
        "resolution": "480p",
        "aspect_ratio": "16:9",
    }

    invalid_prompt = test_client.post(
        "/api/v1/videos",
        json={**valid_payload, "prompt": ""},
    )
    whitespace_prompt = test_client.post(
        "/api/v1/videos",
        json={**valid_payload, "prompt": "   "},
    )
    unsupported_model = test_client.post(
        "/api/v1/videos",
        json={**valid_payload, "model": KLING_IMAGE_MODEL},
    )
    unsupported_resolution = test_client.post(
        "/api/v1/videos",
        json={**valid_payload, "resolution": "360p"},
    )

    assert invalid_prompt.status_code == 422
    assert whitespace_prompt.status_code == 422
    assert unsupported_model.status_code == 400
    assert unsupported_resolution.status_code == 400
    assert db.query(VideoJobDB).count() == 0
    assert CreditService(db).get_balance("image-video-test-user") == 20000


def test_image_video_rejects_missing_image_and_invalid_prompt(client):
    test_client, db, tmp_path = client
    fields = {
        "prompt": "Move the camera slowly.",
        "provider": "fal",
        "model": KLING_IMAGE_MODEL,
        "duration_seconds": "5",
    }

    missing_image = test_client.post(
        "/api/v1/videos/image-to-video",
        data=fields,
    )
    invalid_prompt = test_client.post(
        "/api/v1/videos/image-to-video",
        data={**fields, "prompt": ""},
        files={"image": ("source.png", PNG_IMAGE, "image/png")},
    )
    whitespace_prompt = test_client.post(
        "/api/v1/videos/image-to-video",
        data={**fields, "prompt": "   "},
        files={"image": ("source.png", PNG_IMAGE, "image/png")},
    )
    unsupported_model = test_client.post(
        "/api/v1/videos/image-to-video",
        data={**fields, "model": WAN_MODEL},
        files={"image": ("source.png", PNG_IMAGE, "image/png")},
    )

    assert missing_image.status_code == 422
    assert invalid_prompt.status_code == 422
    assert whitespace_prompt.status_code == 422
    assert unsupported_model.status_code == 400
    assert db.query(VideoJobDB).count() == 0
    assert list((tmp_path / "uploads").glob("*")) == []
    assert CreditService(db).get_balance("image-video-test-user") == 20000


def test_image_video_insufficient_credit_rolls_back_job_and_upload(client):
    test_client, db, tmp_path = client
    account = CreditService(db).repository.get_account("image-video-test-user")
    account.balance_microcredits = 100
    db.commit()

    response = test_client.post(
        "/api/v1/videos/image-to-video",
        data={
            "prompt": "Move the camera slowly.",
            "provider": "fal",
            "model": KLING_IMAGE_MODEL,
            "duration_seconds": "5",
        },
        files={"image": ("source.png", PNG_IMAGE, "image/png")},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Insufficient credits."
    assert db.query(VideoJobDB).count() == 0
    assert list((tmp_path / "uploads").glob("*")) == []
    assert CreditService(db).get_balance("image-video-test-user") == 100


def test_queued_image_video_can_be_cancelled_and_refunded_once(client):
    test_client, db, _ = client
    response = test_client.post(
        "/api/v1/videos/image-to-video",
        data={
            "prompt": "Move the camera slowly toward the subject.",
            "provider": "fal",
            "model": KLING_IMAGE_MODEL,
            "duration_seconds": "5",
        },
        files={"image": ("source.png", PNG_IMAGE, "image/png")},
    )
    assert response.status_code == 200
    job_id = response.json()["job_id"]
    job = db.get(VideoJobDB, job_id)
    assert job is not None
    image_path = Path(job.image_path)

    cancelled = test_client.post(f"/api/v1/videos/{job_id}/cancel")

    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["status"] == "cancelled"
    assert not image_path.exists()
    assert CreditService(db).get_balance("image-video-test-user") == 20000
    assert (
        db.query(CreditLedgerEntryDB)
        .filter(
            CreditLedgerEntryDB.entry_type == "refund",
            CreditLedgerEntryDB.reference_id == job_id,
        )
        .count()
        == 1
    )


def test_worker_resolves_configured_image_model():
    model = _model_for_job("fal", KLING_IMAGE_MODEL)

    assert model.name == "kling"
    assert model.fal_model_id == KLING_IMAGE_MODEL
    assert model.fal_image_model_id == KLING_IMAGE_MODEL
    assert model.supports_image_to_video


def test_fal_image_video_arguments_use_uploaded_image_url():
    kling = get_model("kling")
    image_model = replace(
        kling,
        fal_model_id=kling.fal_image_model_id,
    )
    provider = object.__new__(FalVideoProvider)
    provider.model = image_model

    arguments = provider._build_generation_arguments(
        prompt="Animate the still image.",
        duration_seconds=5,
        image_url="https://fal.media/files/source.png",
    )

    assert arguments == {
        "prompt": "Animate the still image.",
        "image_url": "https://fal.media/files/source.png",
        "duration": "5",
    }
    assert any(
        option.mode == "image-to-video" and option.model == KLING_IMAGE_MODEL
        for option in VIDEO_OPTIONS
    )
