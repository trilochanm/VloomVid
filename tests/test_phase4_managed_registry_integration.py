"""Phase 4 Focused Verification — Managed Registry & Pricing Integration Tests.

Validates:
1. Managed model overrides its matching baseline fallback.
2. Disabled and archived models are excluded from customer options and new job submissions.
3. Unmanaged baseline models retain existing behavior.
4. Missing pricing never becomes zero and generation remains guarded.
5. WAN regression behavior remains unchanged.
6. Existing job snapshots are not unintentionally changed by later model edits.
7. Provider-specific routing and capability validation remain intact.
"""

from decimal import Decimal
from uuid import uuid4
import pytest
from fastapi.testclient import TestClient

from backend.api.app import app
from backend.auth.dependencies import get_current_user
from backend.config import settings
from backend.database.connection import get_db
from backend.database.models import (
    ManagedVideoModelDB,
    ModelPricingDB,
    UserCreditAccountDB,
    UserDB,
    VideoJobDB,
)
from backend.services.credit_service import CreditService
from backend.services.model_management_service import ModelManagementService
from backend.services.pricing_service import PricingService
from backend.services.video_creation_service import VideoCreationService


WAN_MODEL = "fal-ai/wan-25-preview/text-to-video"
KLING_IMAGE_MODEL = "fal-ai/kling-video/v2.5-turbo/pro/image-to-video"
WAN_RATES = {"480p": 50000, "720p": 100000, "1080p": 150000}


def add_baseline_pricing(db):
    """Seed baseline ModelPricingDB rows."""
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
                source="fal.ai baseline WAN pricing",
                pricing_parameters={"rates": WAN_RATES},
                is_active=True,
            ),
            ModelPricingDB(
                id=f"heygen-pricing-{uuid4().hex[:8]}",
                provider="heygen",
                model="heygen",
                input_type="text",
                output_type="video",
                billing_unit="second",
                billing_quantity=1,
                price_usd_micros=20000,
                generation_mode="text-to-video",
                source="HeyGen baseline pricing",
                pricing_parameters={"rates": {"720p": 20000, "1080p": 30000}},
                is_active=True,
            ),
        ]
    )
    db.flush()


@pytest.fixture
def auth_user(db):
    user = UserDB(
        id=f"user-{uuid4().hex[:8]}",
        email="customer@example.com",
        role="customer",
        account_status="active",
        is_active=True,
    )
    db.add(user)
    CreditService(db).repository.create_account(user.id)
    # Grant generous credit balance for tests: 10,000 credits = 1,000,000 microcredits
    CreditService(db).grant_credits(user_id=user.id, amount_microcredits=10000000, entry_type="purchase", description="Initial test credit balance")
    db.commit()
    return user


@pytest.fixture
def client(db, auth_user):
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: auth_user
    test_client = TestClient(app)
    yield test_client
    app.dependency_overrides.clear()


# ===========================================================================
# 1. MANAGED MODEL OVERRIDES BASELINE DEFINITION
# ===========================================================================

def test_managed_model_overrides_baseline_options_and_pricing(db, client):
    """When a managed model is created, it overrides matching baseline options and pricing."""
    add_baseline_pricing(db)

    # Register an admin-managed override for WAN with custom durations and custom price
    managed = ManagedVideoModelDB(
        id="wan",
        provider_id="fal",
        external_model_id=WAN_MODEL,
        display_name="Custom WAN Managed",
        generation_modes=["text-to-video"],
        input_types=["text"],
        supported_durations=[5, 10, 15],  # Custom duration added
        supported_resolutions=["720p"],
        supported_aspect_ratios=["16:9"],
        supports_audio=False,
        pricing_type="per_second",
        price_unit="second",
        billing_quantity=1,
        base_price_usd_micros=80000,  # $0.08/s override (baseline was $0.10 for 720p)
        rates_by_resolution={"720p": 80000},
        is_enabled=True,
        is_archived=False,
    )
    db.add(managed)
    db.commit()

    response = client.get("/api/v1/videos/options")
    assert response.status_code == 200
    data = response.json()

    wan_models = [m for m in data["models"] if m["model"] == WAN_MODEL]
    assert len(wan_models) == 1, "Duplicate baseline was not suppressed by managed model"
    wan = wan_models[0]
    assert wan["name"] == "Custom WAN Managed"
    assert wan["durations_seconds"] == [5, 10, 15]

    # Verify PricingService uses the managed price: 5s at $0.08 = $0.40 cost -> $0.80 value -> 80 credits
    pricing_service = PricingService(db)
    _, provider_cost, customer_value, pricing = pricing_service.estimate_request(
        provider="fal",
        model=WAN_MODEL,
        generation_mode="text-to-video",
        duration_seconds=5,
        resolution="720p",
        aspect_ratio="16:9",
        generate_audio=False,
    )
    assert provider_cost == Decimal("0.400000")
    assert customer_value == Decimal("0.800000")
    assert "Managed model registry" in pricing.source


# ===========================================================================
# 2. DISABLED AND ARCHIVED MODELS ARE EXCLUDED
# ===========================================================================

def test_disabled_and_archived_models_excluded_from_catalog_and_submissions(db, client):
    """Disabled and archived models must not be offered or accepted for new jobs."""
    add_baseline_pricing(db)

    # 1. Intentionally disabled managed model
    disabled_model = ManagedVideoModelDB(
        id="disabled-wan",
        provider_id="fal",
        external_model_id=WAN_MODEL,
        display_name="Disabled WAN",
        generation_modes=["text-to-video"],
        supported_durations=[5, 10],
        base_price_usd_micros=50000,
        is_enabled=False,
        is_archived=False,
    )
    # 2. Archived managed model
    archived_model = ManagedVideoModelDB(
        id="archived-mock",
        provider_id="mock",
        external_model_id="mock/retired-v1",
        display_name="Retired Mock V1",
        generation_modes=["text-to-video"],
        supported_durations=[5],
        base_price_usd_micros=30000,
        is_enabled=False,
        is_archived=True,
    )
    db.add_all([disabled_model, archived_model])
    db.commit()

    # GET /options must NOT offer them in 'models'
    response = client.get("/api/v1/videos/options")
    assert response.status_code == 200
    data = response.json()
    offered_endpoints = [m["model"] for m in data["models"]]
    assert WAN_MODEL not in offered_endpoints
    assert "mock/retired-v1" not in offered_endpoints

    # Disabled models must be listed in unavailable_models
    unavailable_text = " ".join(data["unavailable_models"])
    assert "disabled" in unavailable_text.lower() or "archived" in unavailable_text.lower()

    # Attempting to submit a new job for disabled WAN must be rejected with 400
    sub_res_disabled = client.post(
        "/api/v1/videos",
        json={
            "prompt": "Test submission with disabled model",
            "provider": "fal",
            "model": WAN_MODEL,
            "duration_seconds": 5,
        },
    )
    assert sub_res_disabled.status_code == 400
    assert "disabled" in sub_res_disabled.json()["detail"].lower()

    # Attempting to submit for archived model must be rejected with 400
    sub_res_archived = client.post(
        "/api/v1/videos",
        json={
            "prompt": "Test submission with archived model",
            "provider": "mock",
            "model": "mock/retired-v1",
            "duration_seconds": 5,
        },
    )
    assert sub_res_archived.status_code == 400
    assert "unavailable" in sub_res_archived.json()["detail"].lower() or "archived" in sub_res_archived.json()["detail"].lower()


# ===========================================================================
# 3. UNMANAGED BASELINE MODELS RETAIN EXISTING BEHAVIOR
# ===========================================================================

def test_unmanaged_baseline_models_retain_behavior(db, client, monkeypatch):
    """When no managed record exists for a baseline model, it retains full fallback functionality."""
    add_baseline_pricing(db)

    # Empty managed_video_models table; query options
    service = ModelManagementService(db)
    effective = service.get_effective_models()
    endpoints = {opt.model for opt in effective}

    assert WAN_MODEL in endpoints
    assert "heygen" in endpoints

    # 1. When HEYGEN_API_KEY is not configured and VIDEO_PROVIDER != mock, it is listed in unavailable_models
    monkeypatch.setattr(settings, "HEYGEN_API_KEY", "")
    monkeypatch.setattr(settings, "VIDEO_PROVIDER", "fal")
    response_unavail = client.get("/api/v1/videos/options")
    assert response_unavail.status_code == 200
    data_unavail = response_unavail.json()
    assert any("HEYGEN_API_KEY is not configured" in u for u in data_unavail["unavailable_models"])

    # 2. When configured, HeyGen is offered in customer catalog with baseline attributes
    monkeypatch.setattr(settings, "HEYGEN_API_KEY", "test-heygen-key")
    response = client.get("/api/v1/videos/options")
    assert response.status_code == 200
    data = response.json()

    heygen_opts = [m for m in data["models"] if m["provider"] == "heygen"]
    assert len(heygen_opts) >= 1
    h = heygen_opts[0]
    assert h["durations_seconds"] == [5, 10, 15, 30]
    assert "720p" in h["supported_resolutions"]
    assert "1080p" in h["supported_resolutions"]


# ===========================================================================
# 4. MISSING PRICING NEVER BECOMES ZERO AND REMAINS GUARDED
# ===========================================================================

def test_missing_pricing_never_zero_and_generation_guarded(db, client):
    """Models with zero or missing pricing cannot be priced, offered, or submitted."""
    # 1. Create a model with zero base price
    zero_price_model = ManagedVideoModelDB(
        id="zero-price-model",
        provider_id="mock",
        external_model_id="mock/zero-rate",
        display_name="Zero Price Glitch",
        generation_modes=["text-to-video"],
        supported_durations=[5],
        base_price_usd_micros=0,  # Invalid zero price!
        is_enabled=True,
        is_archived=False,
    )
    db.add(zero_price_model)
    db.commit()

    pricing_service = PricingService(db)
    with pytest.raises(ValueError, match="Invalid or missing pricing"):
        pricing_service.get_pricing(
            provider="mock",
            model="mock/zero-rate",
            generation_mode="text-to-video",
        )

    # It must NOT appear in available customer options
    response = client.get("/api/v1/videos/options")
    assert response.status_code == 200
    data = response.json()
    offered_endpoints = [m["model"] for m in data["models"]]
    assert "mock/zero-rate" not in offered_endpoints

    # Job submission must be rejected
    sub_res = client.post(
        "/api/v1/videos",
        json={
            "prompt": "Test submission with zero pricing",
            "provider": "mock",
            "model": "mock/zero-rate",
            "duration_seconds": 5,
        },
    )
    assert sub_res.status_code == 400


def test_generation_cost_guard_exceeded_budget(db, client):
    """When a model's cost exceeds VIDEO_MAX_JOB_COST_USD, creation is blocked."""
    expensive_model = ManagedVideoModelDB(
        id="expensive-model",
        provider_id="mock",
        external_model_id="mock/ultra-expensive",
        display_name="Ultra Expensive Model",
        generation_modes=["text-to-video"],
        supported_durations=[5],
        base_price_usd_micros=100_000_000,  # $100/s (max job cost is typically $2.50)
        is_enabled=True,
        is_archived=False,
    )
    db.add(expensive_model)
    db.commit()

    sub_res = client.post(
        "/api/v1/videos",
        json={
            "prompt": "Test submission with over-budget model",
            "provider": "mock",
            "model": "mock/ultra-expensive",
            "duration_seconds": 5,
        },
    )
    assert sub_res.status_code == 400
    assert "exceeds" in sub_res.json()["detail"].lower()


# ===========================================================================
# 5. WAN REGRESSION BEHAVIOR REMAINS UNCHANGED
# ===========================================================================

def test_wan_regression_behavior_unchanged(db):
    """Existing resolution-based WAN pricing and validation behave identically."""
    add_baseline_pricing(db)
    pricing_service = PricingService(db)

    # 480p: 5s * $0.05 = $0.25 provider cost -> $0.50 customer value
    _, cost_480, val_480, _ = pricing_service.estimate_request(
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

    # 720p: 5s * $0.10 = $0.50 provider cost -> $1.00 customer value
    _, cost_720, val_720, _ = pricing_service.estimate_request(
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


# ===========================================================================
# 6. JOB SNAPSHOT INTEGRITY PRESERVED ACROSS MODEL EDITS
# ===========================================================================

def test_existing_job_snapshots_preserved_across_model_edits(db, auth_user):
    """Queued jobs retain their submitted cost snapshot even if the model is later edited or disabled."""
    # 1. Create active managed model
    managed = ManagedVideoModelDB(
        id="active-wan",
        provider_id="mock",
        external_model_id="mock/wan-snap-test",
        display_name="Snapshot WAN",
        generation_modes=["text-to-video"],
        supported_durations=[5],
        base_price_usd_micros=50000,
        is_enabled=True,
        is_archived=False,
    )
    db.add(managed)
    db.commit()

    # 2. Submit a job using VideoCreationService
    creation_service = VideoCreationService(db)
    job, customer_value, charged_credits = creation_service.create_video_job(
        user_id=auth_user.id,
        prompt="A sunset over the mountains",
        provider="mock",
        model="mock/wan-snap-test",
        duration_seconds=5,
        generation_mode="text-to-video",
    )
    db.commit()

    # Check job snapshot: 5s * $0.05 = $0.25 -> 250000 micros
    assert job.estimated_cost_usd_micros == 250000
    assert job.status == "queued"

    # 3. Admin later updates model pricing to $0.20/s and disables the model
    managed.base_price_usd_micros = 200000
    managed.is_enabled = False
    db.commit()

    # 4. Reload job: the job's snapshot must NOT have changed!
    reloaded_job = db.get(VideoJobDB, job.id)
    assert reloaded_job.estimated_cost_usd_micros == 250000
    assert reloaded_job.model == "mock/wan-snap-test"
    assert reloaded_job.status == "queued"

    # 5. ModelManagementService blocks deletion of this model because historical job exists
    model_mgmt = ModelManagementService(db)
    with pytest.raises(Exception, match="historical video generation job"):
        model_mgmt.delete_model("active-wan", operator=auth_user)


# ===========================================================================
# 7. CAPABILITY VALIDATION AND PROVIDER ROUTING REMAIN INTACT
# ===========================================================================

def test_capability_validation_and_routing(db, client):
    """Capability checks (resolution, aspect ratio, audio) and mock provider routing remain strict."""
    # Register managed model with strict capabilities
    managed = ManagedVideoModelDB(
        id="strict-model",
        provider_id="mock",
        external_model_id="mock/strict-v1",
        display_name="Strict Capability Model",
        generation_modes=["text-to-video"],
        supported_durations=[5],
        supported_resolutions=["720p"],
        supported_aspect_ratios=["16:9"],
        supports_audio=False,
        base_price_usd_micros=50000,
        is_enabled=True,
        is_archived=False,
    )
    db.add(managed)
    db.commit()

    # 1. Invalid duration
    res_dur = client.post(
        "/api/v1/videos",
        json={
            "prompt": "Test invalid duration",
            "provider": "mock",
            "model": "mock/strict-v1",
            "duration_seconds": 10,  # only 5 supported
        },
    )
    assert res_dur.status_code == 400
    assert "duration is unavailable" in res_dur.json()["detail"].lower()

    # 2. Invalid resolution
    res_res = client.post(
        "/api/v1/videos",
        json={
            "prompt": "Test invalid resolution",
            "provider": "mock",
            "model": "mock/strict-v1",
            "duration_seconds": 5,
            "resolution": "1080p",  # only 720p supported
        },
    )
    assert res_res.status_code == 400
    assert "supported video resolution" in res_res.json()["detail"].lower()

    # 3. Audio requested on model that does not support audio
    res_aud = client.post(
        "/api/v1/videos",
        json={
            "prompt": "Test invalid audio",
            "provider": "mock",
            "model": "mock/strict-v1",
            "duration_seconds": 5,
            "resolution": "720p",
            "aspect_ratio": "16:9",
            "generate_audio": True,
        },
    )
    assert res_aud.status_code == 400
    assert "audio option" in res_aud.json()["detail"].lower()

    # 4. Valid request succeeds
    res_valid = client.post(
        "/api/v1/videos",
        json={
            "prompt": "Valid strict request",
            "provider": "mock",
            "model": "mock/strict-v1",
            "duration_seconds": 5,
            "resolution": "720p",
            "aspect_ratio": "16:9",
        },
    )
    assert res_valid.status_code == 200
    assert "job_id" in res_valid.json()
