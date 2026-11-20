import pytest
from decimal import Decimal
from fastapi.testclient import TestClient

from backend.api.app import app
from backend.auth.dependencies import get_current_user
from backend.config import settings
from backend.database.connection import get_db
from backend.database.models import ModelPricingDB, UserCreditAccountDB, UserDB, VideoJobDB


PNG_IMAGE = (
    b"\x89PNG\r\n\x1a\n"
    b"\x00\x00\x00\rIHDR\x00\x00\x00\x01"
    b"\x00\x00\x00\x01\x08\x06\x00\x00\x00"
)
WAN_MODEL = "fal-ai/wan-25-preview/text-to-video"
KLING_IMAGE_MODEL = "fal-ai/kling-video/v2.5-turbo/pro/image-to-video"

RESTRICTED_FIELDS = [
    "estimated_cost_usd_by_duration",
    "pricing_source",
    "estimated_cost_usd",
    "actual_cost_usd",
    "customer_value_usd",
    "provider_usage_quantity",
    "provider_usage_unit",
]


@pytest.fixture
def safe_client(db, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "OUTPUT_DIR", str(tmp_path))
    monkeypatch.setattr(settings, "FAL_KEY", "test-key")
    user = UserDB(
        id="safe-test-user",
        email="safe-test@example.com",
        password_hash="test-hash",
    )
    db.add(user)
    db.add_all(
        [
            ModelPricingDB(
                id="safe-wan-pricing",
                provider="fal",
                model=WAN_MODEL,
                input_type="text",
                output_type="video",
                billing_unit="second",
                billing_quantity=1,
                price_usd_micros=100000,
                generation_mode="text-to-video",
                pricing_parameters={
                    "rates": {
                        "480p": 50000,
                        "720p": 100000,
                        "1080p": 150000,
                    },
                },
                source="test-provider-source-url",
                is_active=True,
            ),
            ModelPricingDB(
                id="safe-kling-pricing",
                provider="fal",
                model=KLING_IMAGE_MODEL,
                input_type="image",
                output_type="video",
                billing_unit="second",
                billing_quantity=1,
                price_usd_micros=70000,
                generation_mode="image-to-video",
                source="test-provider-kling-url",
                is_active=True,
            ),
            UserCreditAccountDB(
                user_id=user.id,
                balance_microcredits=100_000,
            ),
        ]
    )
    db.commit()

    def override_get_db():
        yield db

    def override_get_current_user():
        return user

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = override_get_current_user

    with TestClient(app) as test_client:
        yield test_client, db

    app.dependency_overrides.pop(get_db, None)
    app.dependency_overrides.pop(get_current_user, None)


def test_options_endpoint_omits_internal_fields(safe_client):
    test_client, _ = safe_client
    response = test_client.get("/api/v1/videos/options")
    assert response.status_code == 200

    data = response.json()
    assert "models" in data
    assert len(data["models"]) > 0

    for model_option in data["models"]:
        for field in RESTRICTED_FIELDS:
            assert field not in model_option, f"{field} must not be in customer options response"
        # Customer-facing fields must be present
        assert "mode" in model_option
        assert "model" in model_option
        assert "durations_seconds" in model_option
        assert "estimated_credits_by_duration" in model_option
        assert "within_job_budget" in model_option


def test_video_creation_omits_internal_fields_and_preserves_db_cost(safe_client):
    test_client, db = safe_client

    response = test_client.post(
        "/api/v1/videos",
        json={
            "prompt": "Cinematic mountain sunset",
            "provider": "fal",
            "model": WAN_MODEL,
            "duration_seconds": 5,
            "resolution": "720p",
            "aspect_ratio": "16:9",
        },
    )
    assert response.status_code == 200
    data = response.json()

    # Verify restricted fields are omitted from customer response
    for field in RESTRICTED_FIELDS:
        assert field not in data, f"{field} must not be in customer create response"
    assert "cost_status" not in data

    # Verify customer-facing generation fields are present
    assert "job_id" in data
    assert data["status"] == "queued"
    assert data["provider"] == "fal"
    assert data["model"] == WAN_MODEL
    assert data["charged_credits"] == 100.0

    # Verify backend persisted cost in database
    db_job = db.get(VideoJobDB, data["job_id"])
    assert db_job is not None
    assert db_job.estimated_cost_usd_micros == 500_000


def test_image_to_video_omits_internal_fields(safe_client):
    test_client, db = safe_client

    response = test_client.post(
        "/api/v1/videos/image-to-video",
        data={
            "prompt": "Animate gentle water ripple",
            "provider": "fal",
            "model": KLING_IMAGE_MODEL,
            "duration_seconds": "5",
        },
        files={"image": ("sample.png", PNG_IMAGE, "image/png")},
    )
    assert response.status_code == 200
    data = response.json()

    for field in RESTRICTED_FIELDS:
        assert field not in data, f"{field} must not be in customer image-to-video response"
    assert "cost_status" not in data

    assert "job_id" in data
    assert data["status"] == "queued"
    assert data["charged_credits"] == 70.0

    db_job = db.get(VideoJobDB, data["job_id"])
    assert db_job is not None
    assert db_job.estimated_cost_usd_micros == 350_000


def test_video_status_omits_internal_fields(safe_client):
    test_client, db = safe_client

    # Create a job first
    create_res = test_client.post(
        "/api/v1/videos",
        json={
            "prompt": "Drone shot of ocean cliffs",
            "provider": "fal",
            "model": WAN_MODEL,
            "duration_seconds": 5,
            "resolution": "720p",
            "aspect_ratio": "16:9",
        },
    )
    assert create_res.status_code == 200
    job_id = create_res.json()["job_id"]

    # Poll status
    status_res = test_client.get(f"/api/v1/videos/{job_id}")
    assert status_res.status_code == 200
    status_data = status_res.json()

    for field in RESTRICTED_FIELDS:
        assert field not in status_data, f"{field} must not be in customer status response"
    assert "cost_status" not in status_data
    assert "provider_request_id" not in status_data

    # Customer fields remain intact
    assert status_data["job_id"] == job_id
    assert status_data["status"] == "queued"
    assert status_data["prompt"] == "Drone shot of ocean cliffs"
    assert status_data["provider"] == "fal"
    assert status_data["model"] == WAN_MODEL
