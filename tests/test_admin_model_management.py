from datetime import datetime, timezone
from uuid import uuid4
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.api.admin_model_routes import router as admin_model_router
from backend.auth.dependencies import get_current_user, require_admin_user
from backend.database.connection import Base, get_db
from backend.database.models import (
    AdminAuditLogDB,
    ManagedVideoModelDB,
    UserDB,
    VideoJobDB,
)
from backend.services.model_management_service import ModelManagementService
from backend.providers.registry import list_models

# ---------------------------------------------------------------------------
# Test Application & Fixtures
# ---------------------------------------------------------------------------

api_app = FastAPI()
api_app.include_router(admin_model_router)


@pytest.fixture
def db_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = TestingSession()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def admin_user(db_session):
    admin = UserDB(
        id=f"admin-{uuid4().hex[:8]}",
        email="admin@prismxp.ai",
        role="admin",
        account_status="active",
        is_active=True,
    )
    db_session.add(admin)
    db_session.commit()
    return admin


@pytest.fixture
def customer_user(db_session):
    customer = UserDB(
        id=f"cust-{uuid4().hex[:8]}",
        email="customer@prismxp.ai",
        role="customer",
        account_status="active",
        is_active=True,
    )
    db_session.add(customer)
    db_session.commit()
    return customer


@pytest.fixture
def admin_client(db_session, admin_user):
    api_app.dependency_overrides[get_db] = lambda: db_session
    api_app.dependency_overrides[require_admin_user] = lambda: admin_user
    api_app.dependency_overrides[get_current_user] = lambda: admin_user
    client = TestClient(api_app)
    yield client
    api_app.dependency_overrides.clear()


@pytest.fixture
def customer_client(db_session, customer_user):
    api_app.dependency_overrides[get_db] = lambda: db_session
    # require_admin_user is NOT overridden to admin; simulate customer auth
    from fastapi import HTTPException, status
    def fail_admin():
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied: administrative role required.")
    api_app.dependency_overrides[require_admin_user] = fail_admin
    api_app.dependency_overrides[get_current_user] = lambda: customer_user
    client = TestClient(api_app)
    yield client
    api_app.dependency_overrides.clear()


# ===========================================================================
# 1. PRECEDENCE & DUAL-LAYER REGISTRY TESTS
# ===========================================================================

def test_precedence_fallback_when_db_empty(db_session):
    """When ManagedVideoModelDB is empty, fallback to baseline in-memory options."""
    service = ModelManagementService(db_session)
    effective = service.get_effective_models()
    names = {opt.name for opt in effective}
    # WAN, HeyGen, Kling, Seedance must be preserved
    assert "wan" in names or "fal-ai/wan-25-preview/text-to-video" in {opt.model for opt in effective}
    assert any(opt.provider == "heygen" for opt in effective)


def test_precedence_managed_model_overrides_fallback(db_session):
    """When a model is configured in DB, the database record takes absolute precedence."""
    service = ModelManagementService(db_session)
    # Register an admin-managed override for wan
    managed = ManagedVideoModelDB(
        id="wan",
        provider_id="fal",
        external_model_id="fal-ai/wan-25-preview/text-to-video",
        display_name="WAN 2.5 Admin Custom Override",
        generation_modes=["text-to-video"],
        input_types=["text"],
        supported_durations=[5, 10, 15],
        supported_resolutions=["720p", "1080p"],
        supported_aspect_ratios=["16:9"],
        supports_audio=False,
        adapter_config={},
        pricing_type="per_second",
        price_unit="second",
        base_price_usd_micros=80000,
        is_enabled=True,
        is_archived=False,
    )
    db_session.add(managed)
    db_session.commit()

    effective = service.get_effective_models()
    wan_options = [opt for opt in effective if opt.model == "fal-ai/wan-25-preview/text-to-video" or opt.name == "WAN 2.5 Admin Custom Override"]
    assert len(wan_options) == 1
    assert wan_options[0].name == "WAN 2.5 Admin Custom Override"
    assert wan_options[0].durations_seconds == (5, 10, 15)


def test_precedence_intentional_disable_not_resurrected(db_session):
    """When an admin disables a model in DB, it MUST NOT reappear through fallback."""
    service = ModelManagementService(db_session)
    managed = ManagedVideoModelDB(
        id="wan",
        provider_id="fal",
        external_model_id="fal-ai/wan-25-preview/text-to-video",
        display_name="Disabled WAN",
        generation_modes=["text-to-video"],
        input_types=["text"],
        supported_durations=[5, 10],
        base_price_usd_micros=50000,
        is_enabled=False,  # Intentionally disabled
        is_archived=False,
    )
    db_session.add(managed)
    db_session.commit()

    effective = service.get_effective_models(include_disabled=False)
    # WAN must NOT be present in active options!
    assert not any(opt.model == "fal-ai/wan-25-preview/text-to-video" for opt in effective)


def test_precedence_archived_model_not_resurrected(db_session):
    """When an admin archives a model in DB, it MUST NOT reappear through fallback."""
    service = ModelManagementService(db_session)
    managed = ManagedVideoModelDB(
        id="wan",
        provider_id="fal",
        external_model_id="fal-ai/wan-25-preview/text-to-video",
        display_name="Archived WAN",
        generation_modes=["text-to-video"],
        input_types=["text"],
        supported_durations=[5, 10],
        base_price_usd_micros=50000,
        is_enabled=False,
        is_archived=True,  # Archived
    )
    db_session.add(managed)
    db_session.commit()

    effective = service.get_effective_models(include_disabled=False)
    assert not any(opt.model == "fal-ai/wan-25-preview/text-to-video" for opt in effective)


# ===========================================================================
# 2. PROVIDER MANAGEMENT API TESTS
# ===========================================================================

def test_list_providers_never_exposes_secrets(admin_client):
    """GET /api/v1/admin/providers lists providers without secret values."""
    response = admin_client.get("/api/v1/admin/providers")
    assert response.status_code == 200
    data = response.json()
    assert "providers" in data
    ids = [p["id"] for p in data["providers"]]
    assert "fal" in ids
    assert "huggingface" in ids
    assert "mock" in ids
    assert "heygen" not in ids

    # include_retired=true includes legacy heygen
    res_all = admin_client.get("/api/v1/admin/providers?include_retired=true")
    assert res_all.status_code == 200
    all_ids = [p["id"] for p in res_all.json()["providers"]]
    assert "heygen" in all_ids

    # Ensure no secret strings or token headers leaked
    resp_text = response.text.lower()
    assert "secret" not in resp_text
    assert "key" not in resp_text or "has_credential" in resp_text


def test_validate_provider_mock(admin_client):
    """POST /api/v1/admin/providers/mock/validate returns ready status."""
    response = admin_client.post("/api/v1/admin/providers/mock/validate")
    assert response.status_code == 200
    data = response.json()
    assert data["provider_id"] == "mock"
    assert data["valid"] is True
    assert data["status"] == "ready"


# ===========================================================================
# 3. MODEL CRUD & AUDIT LOGGING TESTS
# ===========================================================================

def test_create_model_and_audit_log(admin_client, db_session):
    """POST /api/v1/admin/models creates a model and emits an audit log."""
    payload = {
        "id": "test-mock-model",
        "provider_id": "mock",
        "external_model_id": "mock/custom-video",
        "display_name": "Test Mock Video Model",
        "description": "High performance mock model",
        "generation_modes": ["text-to-video", "image-to-video"],
        "input_types": ["text", "image"],
        "supported_durations": [5, 10],
        "supported_resolutions": ["720p", "1080p"],
        "supported_aspect_ratios": ["16:9", "9:16"],
        "supports_audio": True,
        "base_price_usd_micros": 45000,
        "pricing_type": "per_second",
        "price_unit": "second",
        "is_enabled": True,
    }
    response = admin_client.post("/api/v1/admin/models", json=payload)
    assert response.status_code == 201
    created = response.json()
    assert created["id"] == "test-mock-model"
    assert created["display_name"] == "Test Mock Video Model"
    assert created["base_price_usd_micros"] == 45000

    # Verify audit log
    audit = db_session.scalar(
        select(AdminAuditLogDB).where(
            AdminAuditLogDB.action == "admin.model_create",
            AdminAuditLogDB.target_user_id == "test-mock-model",
        )
    )
    assert audit is not None
    assert audit.outcome == "success"
    assert audit.details["id"] == "test-mock-model"


def test_get_and_list_models_with_filters(admin_client, db_session):
    """Test listing models with search, status filters, and pagination."""
    m1 = ManagedVideoModelDB(
        id="alpha-model",
        provider_id="fal",
        external_model_id="fal-ai/alpha",
        display_name="Alpha Generator",
        generation_modes=["text-to-video"],
        supported_durations=[5],
        base_price_usd_micros=50000,
        is_enabled=True,
        is_archived=False,
    )
    m2 = ManagedVideoModelDB(
        id="beta-model",
        provider_id="heygen",
        external_model_id="heygen/beta",
        display_name="Beta Talking Avatar",
        generation_modes=["text-to-video", "image-to-video"],
        supported_durations=[10],
        base_price_usd_micros=30000,
        is_enabled=False,
        is_archived=False,
    )
    db_session.add_all([m1, m2])
    db_session.commit()

    # Search filter
    res_search = admin_client.get("/api/v1/admin/models?search=Alpha")
    assert res_search.status_code == 200
    assert res_search.json()["total"] == 1
    assert res_search.json()["items"][0]["id"] == "alpha-model"

    # Status filter: disabled
    res_disabled = admin_client.get("/api/v1/admin/models?status=disabled")
    assert res_disabled.status_code == 200
    assert any(m["id"] == "beta-model" for m in res_disabled.json()["items"])

    # Single model detail
    res_detail = admin_client.get("/api/v1/admin/models/alpha-model")
    assert res_detail.status_code == 200
    assert res_detail.json()["id"] == "alpha-model"
    assert res_detail.json()["historical_jobs_count"] == 0


def test_update_model_and_audit_log(admin_client, db_session):
    """PUT /api/v1/admin/models/{id} updates properties and records audit log."""
    model = ManagedVideoModelDB(
        id="model-to-update",
        provider_id="mock",
        external_model_id="mock/v1",
        display_name="Old Name",
        generation_modes=["text-to-video"],
        supported_durations=[5],
        base_price_usd_micros=50000,
        is_enabled=True,
    )
    db_session.add(model)
    db_session.commit()

    update_payload = {
        "display_name": "New Upgraded Name",
        "base_price_usd_micros": 40000,
    }
    response = admin_client.put("/api/v1/admin/models/model-to-update", json=update_payload)
    assert response.status_code == 200
    data = response.json()
    assert data["display_name"] == "New Upgraded Name"
    assert data["base_price_usd_micros"] == 40000

    # Audit log check
    audit = db_session.scalar(
        select(AdminAuditLogDB).where(
            AdminAuditLogDB.action == "admin.model_update",
            AdminAuditLogDB.target_user_id == "model-to-update",
        )
    )
    assert audit is not None
    assert "display_name" in audit.details["changes"]


# ===========================================================================
# 4. LIFECYCLE: ENABLE / DISABLE / ARCHIVE / REPLACE / DELETE
# ===========================================================================

def test_toggle_status_and_archive(admin_client, db_session):
    """Test enabling, disabling, and archiving a model with reasons."""
    model = ManagedVideoModelDB(
        id="lifecycle-model",
        provider_id="mock",
        external_model_id="mock/life",
        display_name="Lifecycle Model",
        generation_modes=["text-to-video"],
        supported_durations=[5],
        base_price_usd_micros=50000,
        is_enabled=True,
        is_archived=False,
    )
    db_session.add(model)
    db_session.commit()

    # Disable
    res_disable = admin_client.post(
        "/api/v1/admin/models/lifecycle-model/status",
        json={"is_enabled": False, "reason": "Temporarily taking down for routine provider maintenance"},
    )
    assert res_disable.status_code == 200
    assert res_disable.json()["is_enabled"] is False

    # Archive
    res_archive = admin_client.post(
        "/api/v1/admin/models/lifecycle-model/archive",
        json={"reason": "Model deprecated by upstream provider"},
    )
    assert res_archive.status_code == 200
    assert res_archive.json()["is_archived"] is True
    assert res_archive.json()["is_enabled"] is False


def test_replace_model_workflow(admin_client, db_session):
    """Test guided replacement workflow with capability validation."""
    source = ManagedVideoModelDB(
        id="old-model",
        provider_id="mock",
        external_model_id="mock/v1",
        display_name="Old Legacy Model",
        generation_modes=["text-to-video", "image-to-video"],
        supported_durations=[5],
        base_price_usd_micros=50000,
        is_enabled=True,
        is_archived=False,
    )
    replacement = ManagedVideoModelDB(
        id="new-model",
        provider_id="mock",
        external_model_id="mock/v2",
        display_name="New Model V2",
        generation_modes=["text-to-video", "image-to-video"],
        supported_durations=[5, 10],
        base_price_usd_micros=45000,
        is_enabled=True,
        is_archived=False,
    )
    db_session.add_all([source, replacement])
    db_session.commit()

    # Successful replacement
    res = admin_client.post(
        "/api/v1/admin/models/old-model/replace",
        json={"replacement_model_id": "new-model", "reason": "Upgraded to faster v2 engine"},
    )
    assert res.status_code == 200
    assert res.json()["replaced_by_model_id"] == "new-model"
    assert res.json()["is_enabled"] is False

    # Audit record check
    audit = db_session.scalar(
        select(AdminAuditLogDB).where(
            AdminAuditLogDB.action == "admin.model_replace",
            AdminAuditLogDB.target_user_id == "old-model",
        )
    )
    assert audit is not None
    assert audit.details["replacement_model"] == "new-model"


def test_replace_model_fails_if_replacement_missing_modes(admin_client, db_session):
    """Replacement fails if proposed replacement does not support all modes of source."""
    source = ManagedVideoModelDB(
        id="multi-mode-source",
        provider_id="mock",
        external_model_id="mock/src",
        display_name="Source Model",
        generation_modes=["text-to-video", "image-to-video"],
        supported_durations=[5],
        base_price_usd_micros=50000,
        is_enabled=True,
    )
    replacement = ManagedVideoModelDB(
        id="limited-replacement",
        provider_id="mock",
        external_model_id="mock/rep",
        display_name="Text Only Replacement",
        generation_modes=["text-to-video"],  # Missing image-to-video
        supported_durations=[5],
        base_price_usd_micros=40000,
        is_enabled=True,
    )
    db_session.add_all([source, replacement])
    db_session.commit()

    res = admin_client.post(
        "/api/v1/admin/models/multi-mode-source/replace",
        json={"replacement_model_id": "limited-replacement", "reason": "Attempting incomplete replacement"},
    )
    assert res.status_code == 400
    assert "does not support modes" in res.json()["detail"]


def test_safe_delete_blocked_when_jobs_exist(admin_client, db_session):
    """DELETE /api/v1/admin/models/{id} returns 409 Conflict if jobs reference the model."""
    model = ManagedVideoModelDB(
        id="model-with-jobs",
        provider_id="mock",
        external_model_id="mock/with-jobs",
        display_name="Popular Model",
        generation_modes=["text-to-video"],
        supported_durations=[5],
        base_price_usd_micros=50000,
        is_enabled=True,
    )
    job = VideoJobDB(
        id="test-historical-job-1",
        user_id="user-1",
        prompt="A testing prompt",
        provider="mock",
        model="model-with-jobs",  # References the model
        status="completed",
        duration_seconds=5,
    )
    db_session.add_all([model, job])
    db_session.commit()

    res = admin_client.delete("/api/v1/admin/models/model-with-jobs")
    assert res.status_code == 409
    assert "Archive the model instead" in res.json()["detail"]

    # Model must still exist
    assert db_session.scalar(select(ManagedVideoModelDB).where(ManagedVideoModelDB.id == "model-with-jobs")) is not None


def test_safe_delete_succeeds_when_no_jobs(admin_client, db_session):
    """DELETE /api/v1/admin/models/{id} deletes unused model and writes audit log."""
    model = ManagedVideoModelDB(
        id="unused-model",
        provider_id="mock",
        external_model_id="mock/unused",
        display_name="Unused Draft Model",
        generation_modes=["text-to-video"],
        supported_durations=[5],
        base_price_usd_micros=50000,
        is_enabled=True,
    )
    db_session.add(model)
    db_session.commit()

    res = admin_client.delete("/api/v1/admin/models/unused-model")
    assert res.status_code == 204
    assert db_session.scalar(select(ManagedVideoModelDB).where(ManagedVideoModelDB.id == "unused-model")) is None

    # Audit check
    audit = db_session.scalar(
        select(AdminAuditLogDB).where(
            AdminAuditLogDB.action == "admin.model_delete",
            AdminAuditLogDB.target_user_id == "unused-model",
        )
    )
    assert audit is not None


# ===========================================================================
# 5. AUTHORIZATION SECURITY
# ===========================================================================

def test_customer_cannot_access_admin_model_api(customer_client):
    """Customer accounts must be blocked with 403 Forbidden on all admin endpoints."""
    assert customer_client.get("/api/v1/admin/providers").status_code == 403
    assert customer_client.get("/api/v1/admin/models").status_code == 403
    assert customer_client.post("/api/v1/admin/models", json={"id": "x"}).status_code == 403


# ===========================================================================
# 6. RESILIENCE, MIGRATION SAFETY & PRICING GUARDS
# ===========================================================================

def test_list_models_unmigrated_table_returns_200_with_warning(admin_client, db_session):
    """
    When managed_video_models table does not exist, GET /api/v1/admin/models
    must return HTTP 200 with items=[], total=0, and a warning, rather than crashing with HTTP 500.
    """
    # Temporarily drop managed_video_models table from test database
    ManagedVideoModelDB.__table__.drop(db_session.bind)
    try:
        res = admin_client.get("/api/v1/admin/models")
        assert res.status_code == 200
        data = res.json()
        assert data["items"] == []
        assert data["total"] == 0
        assert "not initialized" in data["warning"]
    finally:
        # Re-create table for subsequent fixtures
        ManagedVideoModelDB.__table__.create(db_session.bind)


def test_create_model_rejects_non_positive_pricing(admin_client):
    """Strict cost guard: base_price_usd_micros <= 0 must be rejected with 422."""
    payload_zero = {
        "id": "zero-price-test",
        "provider_id": "fal",
        "external_model_id": "fal-ai/wan-25-preview/text-to-video",
        "display_name": "Zero Price Test",
        "generation_modes": ["text-to-video"],
        "supported_durations": [5],
        "base_price_usd_micros": 0,
    }
    res_zero = admin_client.post("/api/v1/admin/models", json=payload_zero)
    assert res_zero.status_code == 422

    payload_neg = dict(payload_zero, id="neg-price-test", base_price_usd_micros=-100)
    res_neg = admin_client.post("/api/v1/admin/models", json=payload_neg)
    assert res_neg.status_code == 422


def test_create_model_on_unmigrated_table_returns_clean_400(admin_client, db_session):
    """When table is missing, creating a model returns HTTP 400 with a migration notice, not HTTP 500."""
    ManagedVideoModelDB.__table__.drop(db_session.bind)
    try:
        payload = {
            "id": "valid-model",
            "provider_id": "fal",
            "external_model_id": "fal-ai/wan-25-preview/text-to-video",
            "display_name": "Valid Model",
            "generation_modes": ["text-to-video"],
            "supported_durations": [5],
            "base_price_usd_micros": 50000,
        }
        res = admin_client.post("/api/v1/admin/models", json=payload)
        assert res.status_code == 400
        assert "migrations before creating managed models" in res.json()["detail"]
    finally:
        ManagedVideoModelDB.__table__.create(db_session.bind)


def test_provider_classification_and_preferred_status(admin_client):
    """Verify provider discovery metadata classifies Fal.ai as preferred and direct HeyGen as retired."""
    res = admin_client.get("/api/v1/admin/providers")
    assert res.status_code == 200
    providers = {p["id"]: p for p in res.json()["providers"]}

    # Fal.ai must be preferred active provider
    assert providers["fal"]["is_preferred"] is True
    assert "Preferred integration" in providers["fal"]["description"]

    # Active provider list must only contain active providers, excluding retired direct HeyGen
    assert "heygen" not in providers
    assert "huggingface" in providers
    assert "mock" in providers

    # include_retired=true returns legacy HeyGen for audit/inspection
    res_all = admin_client.get("/api/v1/admin/providers?include_retired=true")
    assert res_all.status_code == 200
    all_providers = {p["id"]: p for p in res_all.json()["providers"]}
    assert "heygen" in all_providers
    assert all_providers["heygen"]["is_preferred"] is False
    assert "legacy adapter" in all_providers["heygen"]["description"]


def test_provider_model_counts_empty_managed_registry(admin_client):
    """When managed registry is empty, provider card shows baseline count without false zero."""
    res = admin_client.get("/api/v1/admin/providers")
    assert res.status_code == 200
    providers = {p["id"]: p for p in res.json()["providers"]}

    fal_base_total = len([m for m in list_models() if m.provider == "fal"])
    fal = providers["fal"]
    assert fal["models_count"] == fal_base_total
    assert fal["managed_models_count"] == 0
    assert fal["baseline_models_count"] == fal_base_total


def test_provider_model_counts_with_managed_records_and_overrides(admin_client, db_session):
    """Managed models and baseline models are counted accurately without double-counting overrides."""
    # Add an override for baseline 'wan' and a brand new managed model
    m1 = ManagedVideoModelDB(
        id="wan",
        provider_id="fal",
        external_model_id="fal-ai/wan/t2v-managed-override",
        display_name="WAN 2.5 Managed Override",
        generation_modes=["text-to-video"],
        supported_durations=[5, 10],
        supported_resolutions=["720p", "1080p"],
        supported_aspect_ratios=["16:9"],
        pricing_type="per_second",
        price_unit="second",
        base_price_usd_micros=50000,
        is_enabled=True,
        is_archived=False,
    )
    m2 = ManagedVideoModelDB(
        id="custom-avatar-v1",
        provider_id="fal",
        external_model_id="fal-ai/heygen/avatar-custom",
        display_name="Custom Fal Avatar",
        generation_modes=["text-to-video"],
        supported_durations=[5],
        supported_resolutions=["720p"],
        supported_aspect_ratios=["16:9"],
        pricing_type="per_second",
        price_unit="second",
        base_price_usd_micros=60000,
        is_enabled=True,
        is_archived=False,
    )
    db_session.add(m1)
    db_session.add(m2)
    db_session.commit()

    res = admin_client.get("/api/v1/admin/providers")
    assert res.status_code == 200
    fal = {p["id"]: p for p in res.json()["providers"]}["fal"]

    fal_base_total = len([m for m in list_models() if m.provider == "fal"])
    # 2 managed models
    assert fal["managed_models_count"] == 2
    # baseline models (wan is overridden)
    assert fal["baseline_models_count"] == fal_base_total - 1
    # Total available: 2 + (fal_base_total - 1)
    assert fal["models_count"] == 2 + fal_base_total - 1


def test_provider_model_counts_with_archived_managed_override(admin_client, db_session):
    """Archiving a managed override does not resurrect baseline or count as active managed model."""
    m_archived = ManagedVideoModelDB(
        id="wan",
        provider_id="fal",
        external_model_id="fal-ai/wan/t2v-archived-override",
        display_name="WAN 2.5 Archived Override",
        generation_modes=["text-to-video"],
        supported_durations=[5],
        supported_resolutions=["720p"],
        supported_aspect_ratios=["16:9"],
        pricing_type="per_second",
        price_unit="second",
        base_price_usd_micros=50000,
        is_enabled=False,
        is_archived=True,
    )
    db_session.add(m_archived)
    db_session.commit()

    res = admin_client.get("/api/v1/admin/providers")
    assert res.status_code == 200
    fal = {p["id"]: p for p in res.json()["providers"]}["fal"]

    fal_base_total = len([m for m in list_models() if m.provider == "fal"])
    # 0 active managed models (archived is not counted)
    assert fal["managed_models_count"] == 0
    # baseline models (anti-resurrection: 'wan' remains overridden/suppressed)
    assert fal["baseline_models_count"] == fal_base_total - 1
    # Total available
    assert fal["models_count"] == fal_base_total - 1


def test_provider_model_counts_unmigrated_table_fallback(admin_client, db_session):
    """When managed_video_models table is missing, cleanly falls back to baseline counts."""
    ManagedVideoModelDB.__table__.drop(db_session.bind)
    try:
        res = admin_client.get("/api/v1/admin/providers")
        assert res.status_code == 200
        fal_base_total = len([m for m in list_models() if m.provider == "fal"])
        fal = {p["id"]: p for p in res.json()["providers"]}["fal"]
        assert fal["models_count"] == fal_base_total
        assert fal["managed_models_count"] == 0
        assert fal["baseline_models_count"] == fal_base_total
    finally:
        ManagedVideoModelDB.__table__.create(db_session.bind)


def test_provider_model_counts_unexpected_db_error_is_raised(db_session):
    """Unexpected database errors (e.g. locks, connection failure) are re-raised and not swallowed."""
    from unittest.mock import MagicMock
    from sqlalchemy.exc import OperationalError

    mock_db = MagicMock()
    mock_db.execute.side_effect = OperationalError("database is locked", {}, Exception("sqlite3.OperationalError"))

    service = ModelManagementService(db=mock_db)
    with pytest.raises(OperationalError) as exc_info:
        service.list_providers()

    assert "database is locked" in str(exc_info.value)
