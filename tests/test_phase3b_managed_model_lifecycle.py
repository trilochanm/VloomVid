"""Phase 3B — Isolated Managed Model API Regression Tests.

Validates:
1. Registering a baseline override via the authenticated admin REST API exposes
   exactly one overridden entry in /videos/options with managed parameters.
2. Attempting duplicate model registration returns HTTP 400 Bad Request.
3. Full enable/disable roundtrip:
   - Enabled model appears in customer options.
   - Disabled model disappears and does not fall back to baseline (Anti-Resurrection).
   - Re-enabled model reappears with managed configuration.
4. Model deletion is blocked with HTTP 409 Conflict when a historical job references
   its external_image_model_id.
5. Archiving via admin API marks the model archived and disabled, excluding it from
   customer options and preventing resurrection.

All tests execute against an isolated in-memory SQLite database.
Zero modifications are made to video_generator.db or production files.
"""

from decimal import Decimal
from uuid import uuid4
import pytest
from fastapi.testclient import TestClient

from backend.api.app import app
from backend.auth.dependencies import get_current_user, require_admin_user
from backend.config import settings
from backend.database.connection import get_db
from backend.database.models import (
    AdminAuditLogDB,
    ManagedVideoModelDB,
    ModelPricingDB,
    UserDB,
    VideoJobDB,
)
from backend.database.seed import FAL_PRICING
from backend.services.credit_service import CreditService


def seed_test_pricing(db):
    """Seed baseline pricing into the isolated test database."""
    for item in FAL_PRICING:
        if not db.get(ModelPricingDB, item["id"]):
            db.add(ModelPricingDB(**item))
    db.commit()


@pytest.fixture
def admin_user(db):
    """Create an authorized admin user in the isolated test database."""
    user = UserDB(
        id=f"admin-{uuid4().hex[:8]}",
        email="admin@prismxp.ai",
        role="admin",
        account_status="active",
        is_active=True,
    )
    db.add(user)
    CreditService(db).repository.create_account(user.id)
    CreditService(db).grant_credits(
        user_id=user.id,
        amount_microcredits=10000000,
        entry_type="purchase",
        description="Admin test balance",
    )
    db.commit()
    return user


@pytest.fixture
def customer_user(db):
    """Create an active customer user in the isolated test database."""
    user = UserDB(
        id=f"customer-{uuid4().hex[:8]}",
        email="customer@prismxp.ai",
        role="customer",
        account_status="active",
        is_active=True,
    )
    db.add(user)
    CreditService(db).repository.create_account(user.id)
    CreditService(db).grant_credits(
        user_id=user.id,
        amount_microcredits=10000000,
        entry_type="purchase",
        description="Customer test balance",
    )
    db.commit()
    return user


@pytest.fixture
def admin_client(db, admin_user):
    """FastAPI TestClient authenticated as an admin against the isolated DB."""
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: admin_user
    app.dependency_overrides[require_admin_user] = lambda: admin_user
    test_client = TestClient(app)
    yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def customer_client(db, customer_user):
    """FastAPI TestClient authenticated as a customer against the isolated DB."""
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: customer_user
    test_client = TestClient(app)
    yield test_client
    app.dependency_overrides.clear()


# =============================================================================
# 1. BASELINE OVERRIDE VIA ADMIN REST API
# =============================================================================

def test_admin_register_baseline_override_rest_api(db, admin_client, customer_client):
    """
    Test Case 1: Register an override for baseline model 'wan' through POST /api/v1/admin/models.
    Verify:
    - HTTP 201 Created with audit log recorded.
    - Exactly one entry in /api/v1/videos/options for the endpoint.
    - Options expose the custom managed configuration (name, durations, price).
    - Duplicate baseline model is completely suppressed.
    """
    seed_test_pricing(db)

    # WAN baseline endpoint
    wan_endpoint = "fal-ai/wan-25-preview/text-to-video"

    # Verify baseline is currently offered before override
    resp_before = customer_client.get("/api/v1/videos/options?generation_mode=text-to-video")
    assert resp_before.status_code == 200
    baseline_wan = next(m for m in resp_before.json()["models"] if m["model"] == wan_endpoint)
    assert baseline_wan["name"] == "wan"
    assert baseline_wan["durations_seconds"] == [5, 10]
    # Baseline 720p 5s: $0.10/s -> 100 credits
    assert baseline_wan["estimated_credits_by_duration"]["5"] == 100.0

    # Register an admin override with custom rates, display name, and durations
    override_payload = {
        "id": "wan",
        "provider_id": "fal",
        "external_model_id": wan_endpoint,
        "display_name": "WAN 2.5 Studio Pro (Managed)",
        "description": "Administrator managed override for WAN",
        "generation_modes": ["text-to-video"],
        "input_types": ["text"],
        "supported_durations": [5, 10, 15],  # Custom duration 15s added
        "supported_resolutions": ["720p", "1080p"],
        "supported_aspect_ratios": ["16:9", "9:16"],
        "supports_audio": False,
        "base_price_usd_micros": 80000,  # $0.080/s override (vs $0.100 baseline)
        "rates_by_resolution": {"720p": 80000, "1080p": 120000},
        "pricing_type": "per_second",
        "price_unit": "second",
        "billing_quantity": 1,
        "is_enabled": True,
    }

    create_resp = admin_client.post("/api/v1/admin/models", json=override_payload)
    assert create_resp.status_code == 201
    created_data = create_resp.json()
    assert created_data["id"] == "wan"
    assert created_data["display_name"] == "WAN 2.5 Studio Pro (Managed)"
    assert created_data["base_price_usd_micros"] == 80000

    # Verify audit log entry
    audit = db.query(AdminAuditLogDB).filter(
        AdminAuditLogDB.action == "admin.model_create",
        AdminAuditLogDB.target_user_id == "wan",
    ).first()
    assert audit is not None
    assert audit.outcome == "success"

    # Query customer options endpoint
    resp_after = customer_client.get("/api/v1/videos/options?generation_mode=text-to-video")
    assert resp_after.status_code == 200
    after_models = resp_after.json()["models"]

    # Must contain EXACTLY ONE entry for the WAN endpoint
    wan_matches = [m for m in after_models if m["model"] == wan_endpoint]
    assert len(wan_matches) == 1, "Duplicate baseline entry was not suppressed by managed override"

    overridden_wan = wan_matches[0]
    assert overridden_wan["name"] == "WAN 2.5 Studio Pro (Managed)"
    assert overridden_wan["durations_seconds"] == [5, 10, 15]

    # Verify customer pricing reflects the managed $0.080/s rate (80 cr @ 5s with 50% margin)
    assert overridden_wan["estimated_credits_by_duration"]["5"] == 80.0
    assert overridden_wan["estimated_credits_by_duration"]["10"] == 160.0
    assert overridden_wan["estimated_credits_by_duration"]["15"] == 240.0


# =============================================================================
# 2. DUPLICATE REGISTRATION REJECTION
# =============================================================================

def test_admin_duplicate_model_registration_rejected(db, admin_client):
    """
    Test Case 2: Attempting to register an already-existing model ID via POST /api/v1/admin/models
    must return HTTP 400 Bad Request with an explicit error message.
    """
    seed_test_pricing(db)

    payload = {
        "id": "test-unique-model",
        "provider_id": "mock",
        "external_model_id": "mock/unique-test",
        "display_name": "Unique Mock Model",
        "generation_modes": ["text-to-video"],
        "supported_durations": [5],
        "base_price_usd_micros": 50000,
        "is_enabled": True,
    }

    # First registration must succeed
    resp1 = admin_client.post("/api/v1/admin/models", json=payload)
    assert resp1.status_code == 201

    # Second registration with identical ID must fail with 400 Bad Request
    resp2 = admin_client.post("/api/v1/admin/models", json=payload)
    assert resp2.status_code == 400
    assert "already exists" in resp2.json()["detail"]


# =============================================================================
# 3. FULL ENABLE / DISABLE ROUNDTRIP (ANTI-RESURRECTION VERIFICATION)
# =============================================================================

def test_admin_full_cycle_status_toggle_and_restoration(db, admin_client, customer_client):
    """
    Test Case 3: Full cycle enable/disable roundtrip via admin API:
    1. Active managed model appears in customer options.
    2. Disabling via POST /status removes model from options and prevents baseline resurrection.
    3. Re-enabling via POST /status restores model with managed configuration.
    """
    seed_test_pricing(db)
    wan_endpoint = "fal-ai/wan-25-preview/text-to-video"

    # Register managed override
    payload = {
        "id": "wan",
        "provider_id": "fal",
        "external_model_id": wan_endpoint,
        "display_name": "Managed WAN Lifecycle",
        "generation_modes": ["text-to-video"],
        "supported_durations": [5, 10, 15],
        "base_price_usd_micros": 75000,
        "is_enabled": True,
    }
    create_resp = admin_client.post("/api/v1/admin/models", json=payload)
    assert create_resp.status_code == 201

    # Step A: Verify enabled model is available in customer options
    opts_a = customer_client.get("/api/v1/videos/options?generation_mode=text-to-video").json()
    assert any(m["name"] == "Managed WAN Lifecycle" for m in opts_a["models"])

    # Step B: Disable via Admin API
    disable_resp = admin_client.post(
        "/api/v1/admin/models/wan/status",
        json={"is_enabled": False, "reason": "Temporarily disabling for infrastructure maintenance"},
    )
    assert disable_resp.status_code == 200
    assert disable_resp.json()["is_enabled"] is False

    # Verify audit log for disablement
    audit_disable = db.query(AdminAuditLogDB).filter(
        AdminAuditLogDB.action == "admin.model_disable",
        AdminAuditLogDB.target_user_id == "wan",
    ).first()
    assert audit_disable is not None

    # Verify customer options: model is NOT available and baseline did NOT resurrect (ADR-002)
    opts_b = customer_client.get("/api/v1/videos/options?generation_mode=text-to-video").json()
    offered_endpoints_b = [m["model"] for m in opts_b["models"]]
    assert wan_endpoint not in offered_endpoints_b, "Disabled model resurrected or was not excluded"
    assert any("Managed WAN Lifecycle" in unavail and "disabled by administrator" in unavail for unavail in opts_b["unavailable_models"])

    # Step C: Re-enable via Admin API
    enable_resp = admin_client.post(
        "/api/v1/admin/models/wan/status",
        json={"is_enabled": True, "reason": "Maintenance complete, restoring model"},
    )
    assert enable_resp.status_code == 200
    assert enable_resp.json()["is_enabled"] is True

    # Verify audit log for re-enablement
    audit_enable = db.query(AdminAuditLogDB).filter(
        AdminAuditLogDB.action == "admin.model_enable",
        AdminAuditLogDB.target_user_id == "wan",
    ).first()
    assert audit_enable is not None

    # Verify customer options: model is restored with managed parameters intact
    opts_c = customer_client.get("/api/v1/videos/options?generation_mode=text-to-video").json()
    restored_wan = next(m for m in opts_c["models"] if m["model"] == wan_endpoint)
    assert restored_wan["name"] == "Managed WAN Lifecycle"
    assert restored_wan["durations_seconds"] == [5, 10, 15]


# =============================================================================
# 4. SAFE DELETION BLOCKED BY IMAGE ENDPOINT HISTORICAL JOB
# =============================================================================

def test_admin_safe_delete_blocked_by_image_model_id_job(db, admin_client):
    """
    Test Case 4: DELETE /api/v1/admin/models/{id} returns HTTP 409 Conflict when
    a historical job references its external_image_model_id (ADR-006 historical job integrity).
    """
    seed_test_pricing(db)

    # Register dual-mode model with distinct text and image endpoints
    payload = {
        "id": "dual-mode-model",
        "provider_id": "fal",
        "external_model_id": "fal-ai/dual/text-to-video",
        "external_image_model_id": "fal-ai/dual/image-to-video",
        "display_name": "Dual Mode Generator",
        "generation_modes": ["text-to-video", "image-to-video"],
        "input_types": ["text", "image"],
        "supported_durations": [5],
        "base_price_usd_micros": 50000,
        "is_enabled": True,
    }
    create_resp = admin_client.post("/api/v1/admin/models", json=payload)
    assert create_resp.status_code == 201

    # Insert a historical job referencing the external_image_model_id
    historical_job = VideoJobDB(
        id=f"job-{uuid4().hex[:8]}",
        user_id="user-historical-1",
        prompt="Image to video historical test",
        provider="fal",
        model="fal-ai/dual/image-to-video",  # References the image endpoint!
        status="completed",
        duration_seconds=5,
    )
    db.add(historical_job)
    db.commit()

    # Attempt hard deletion of the model
    del_resp = admin_client.delete("/api/v1/admin/models/dual-mode-model")
    assert del_resp.status_code == 409
    assert "historical video generation job(s) reference it" in del_resp.json()["detail"]
    assert "Archive the model instead" in del_resp.json()["detail"]

    # Model record must still exist in database
    model_in_db = db.query(ManagedVideoModelDB).filter(ManagedVideoModelDB.id == "dual-mode-model").first()
    assert model_in_db is not None
    assert model_in_db.id == "dual-mode-model"


# =============================================================================
# 5. ARCHIVE SOFT-RETIREMENT AND EXCLUSION
# =============================================================================

def test_admin_archive_soft_retires_model_and_excludes_from_options(db, admin_client, customer_client):
    """
    Test Case 5: POST /api/v1/admin/models/{id}/archive marks the model archived
    and disabled, writes an audit log, and excludes it from customer options without baseline resurrection.
    """
    seed_test_pricing(db)

    payload = {
        "id": "model-to-archive",
        "provider_id": "fal",
        "external_model_id": "fal-ai/deprecated/v1",
        "display_name": "Deprecated Model V1",
        "generation_modes": ["text-to-video"],
        "supported_durations": [5],
        "base_price_usd_micros": 40000,
        "is_enabled": True,
    }
    create_resp = admin_client.post("/api/v1/admin/models", json=payload)
    assert create_resp.status_code == 201

    # Verify model is available before archiving
    opts_before = customer_client.get("/api/v1/videos/options?generation_mode=text-to-video").json()
    assert any(m["model"] == "fal-ai/deprecated/v1" for m in opts_before["models"])

    # Archive via Admin API
    archive_resp = admin_client.post(
        "/api/v1/admin/models/model-to-archive/archive",
        json={"reason": "Provider retired endpoint v1 in favor of v2"},
    )
    assert archive_resp.status_code == 200
    archived_data = archive_resp.json()
    assert archived_data["is_archived"] is True
    assert archived_data["is_enabled"] is False

    # Verify DB state
    model_in_db = db.query(ManagedVideoModelDB).filter(ManagedVideoModelDB.id == "model-to-archive").first()
    assert model_in_db.is_archived is True
    assert model_in_db.is_enabled is False

    # Verify audit log
    audit = db.query(AdminAuditLogDB).filter(
        AdminAuditLogDB.action == "admin.model_archive",
        AdminAuditLogDB.target_user_id == "model-to-archive",
    ).first()
    assert audit is not None
    assert audit.reason == "Provider retired endpoint v1 in favor of v2"

    # Verify customer options: excluded from active models and listed in unavailable_models
    opts_after = customer_client.get("/api/v1/videos/options?generation_mode=text-to-video").json()
    assert not any(m["model"] == "fal-ai/deprecated/v1" for m in opts_after["models"])
    assert any("Deprecated Model V1" in u and "archived by administrator" in u for u in opts_after["unavailable_models"])
