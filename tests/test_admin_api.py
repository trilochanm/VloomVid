from datetime import datetime, timedelta, timezone
from typing import Optional
from uuid import uuid4
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from backend.api.app import app
from backend.auth.jwt import create_access_token
from backend.auth.password import hash_password
from backend.database.connection import Base, get_db
from backend.database.models import (
    AccountDeletionRequestDB,
    AdminAuditLogDB,
    UserDB,
    UserOAuthAccountDB,
    VideoJobDB,
)


@pytest.fixture
def test_db_session():
    """
    Creates an isolated in-memory SQLite database instance for Admin API testing.
    Initializes all tables matching the current Alembic schema head.
    """
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)

    TestingSessionLocal = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
    )
    session = TestingSessionLocal()

    def override_get_db():
        try:
            yield session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db

    try:
        yield session
    finally:
        session.close()
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture
def client(test_db_session):
    return TestClient(app)


def create_user(
    db: Session,
    email: str,
    role: str = "customer",
    account_status: str = "active",
    is_active: bool = True,
    has_password: bool = True,
    created_at: Optional[datetime] = None,
) -> UserDB:
    now = created_at or datetime.now(timezone.utc)
    user = UserDB(
        id=str(uuid4()),
        email=email,
        password_hash=hash_password("ValidPassword123!") if has_password else None,
        is_active=is_active,
        role=role,
        account_status=account_status,
        suspension_reason="Terms violation" if account_status == "suspended" else None,
        created_at=now,
        updated_at=now,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def create_audit_log(
    db: Session,
    admin_id: str,
    action: str = "admin.provision_role",
    target_user_id: str | None = None,
) -> AdminAuditLogDB:
    now = datetime.now(timezone.utc)
    log = AdminAuditLogDB(
        id=str(uuid4()),
        admin_user_id=admin_id,
        target_user_id=target_user_id,
        action=action,
        reason="Administrative action",
        outcome="success",
        details={"channel": "test"},
        created_at=now,
    )
    db.add(log)
    db.commit()
    db.refresh(log)
    return log


# ===========================================================================
# 1. Admin Overview Tests (/api/v1/admin/overview)
# ===========================================================================

def test_admin_overview_metrics_success(test_db_session, client):
    admin = create_user(test_db_session, "superadmin@trelonlabs.com", role="superadmin")
    create_user(test_db_session, "active_cust@example.com", role="customer", account_status="active")
    create_user(test_db_session, "suspended_cust@example.com", role="customer", account_status="suspended")
    create_user(test_db_session, "deactivated_cust@example.com", role="customer", account_status="deactivated")
    create_user(test_db_session, "deleted_cust@example.com", role="customer", account_status="deleted")

    # Add a pending deletion request
    del_req = AccountDeletionRequestDB(
        id=str(uuid4()),
        user_id=str(uuid4()),
        status="pending",
        reason="Privacy request",
        created_at=datetime.now(timezone.utc),
    )
    test_db_session.add(del_req)

    # Add audit logs
    create_audit_log(test_db_session, admin.id, action="admin.overview_test")
    test_db_session.commit()

    token = create_access_token(admin.id)
    response = client.get(
        "/api/v1/admin/overview",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["total_users"] == 5
    assert data["active_users"] == 2  # superadmin + active_cust
    assert data["suspended_users"] == 1
    assert data["deactivated_users"] == 1
    assert data["deleted_users"] == 1
    assert data["total_customers"] == 4
    assert data["total_admins"] == 0
    assert data["total_superadmins"] == 1
    assert data["pending_deletion_requests"] == 1
    assert data["total_audit_logs"] >= 1
    assert data["new_registrations_7d"] == 5
    assert data["new_registrations_30d"] == 5


def test_admin_overview_new_registration_windows(test_db_session, client):
    admin = create_user(test_db_session, "overview_admin@trelonlabs.com", role="admin")
    token = create_access_token(admin.id)

    now = datetime.now(timezone.utc)
    # Admin is created at 'now' (counted in 7d and 30d)

    # 1. User registered 3 days ago (in 7d and 30d)
    create_user(test_db_session, "user_3d@example.com", created_at=now - timedelta(days=3))

    # 2. User registered 14 days ago (NOT in 7d, YES in 30d)
    create_user(test_db_session, "user_14d@example.com", created_at=now - timedelta(days=14))

    # 3. User registered 45 days ago (NOT in 7d, NOT in 30d)
    create_user(test_db_session, "user_45d@example.com", created_at=now - timedelta(days=45))

    response = client.get(
        "/api/v1/admin/overview",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["total_users"] == 4
    # Admin (now) + user_3d = 2
    assert data["new_registrations_7d"] == 2
    # Admin (now) + user_3d + user_14d = 3
    assert data["new_registrations_30d"] == 3


def test_admin_overview_video_job_operations(test_db_session, client):
    admin = create_user(test_db_session, "ops_admin@trelonlabs.com", role="admin")
    customer = create_user(test_db_session, "job_cust@example.com", role="customer")
    token = create_access_token(admin.id)

    now = datetime.now(timezone.utc)

    # Helper to insert a video job
    def make_job(status: str, error: str | None = None, latency: int | None = None):
        job = VideoJobDB(
            id=str(uuid4()),
            user_id=customer.id,
            prompt="A cinematic drone shot over a mountain",
            provider="fal-ai",
            model="wan2.2",
            status=status,
            duration_seconds=5,
            image_path="/storage/inputs/input.png",
            output_path="/storage/outputs/video.mp4" if status == "completed" else None,
            error=error,
            generation_settings={"seed": 42, "fps": 24},
            latency_ms=latency,
            created_at=now,
        )
        test_db_session.add(job)
        return job

    # Create 2 completed, 1 processing, 1 queued, 2 failed, 1 cancelled
    make_job("completed", latency=4500)
    make_job("completed", latency=4200)
    make_job("processing")
    make_job("queued")
    make_job("failed", error="CUDA out of memory", latency=1200)
    make_job("failed", error="Rate limit exceeded by provider", latency=300)
    make_job("cancelled")
    test_db_session.commit()

    response = client.get(
        "/api/v1/admin/overview",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    data = response.json()

    # 1. Total jobs
    assert data["total_video_jobs"] == 7

    # 2. Grouped by status
    status_map = data["video_jobs_by_status"]
    assert status_map["completed"] == 2
    assert status_map["processing"] == 1
    assert status_map["queued"] == 1
    assert status_map["failed"] == 2
    assert status_map["cancelled"] == 1

    # 3. Recently failed jobs
    failed_jobs = data["recent_failed_jobs"]
    assert len(failed_jobs) == 2
    for fj in failed_jobs:
        assert fj["user_id"] == customer.id
        assert fj["provider"] == "fal-ai"
        assert fj["model"] == "wan2.2"
        assert fj["error"] in ["CUDA out of memory", "Rate limit exceeded by provider"]
        # Ensure sensitive / private customer data is NOT leaked
        assert "prompt" not in fj
        assert "image_path" not in fj
        assert "output_path" not in fj
        assert "generation_settings" not in fj


def test_admin_overview_forbidden_for_customer(test_db_session, client):
    customer = create_user(test_db_session, "regular_customer@example.com", role="customer")
    token = create_access_token(customer.id)

    response = client.get(
        "/api/v1/admin/overview",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 403
    assert response.json()["detail"] == "Administrator access required."


def test_admin_overview_unauthorized_for_inactive_admin(test_db_session, client):
    inactive_admin = create_user(test_db_session, "inactive_admin@example.com", role="admin", is_active=False)
    token = create_access_token(inactive_admin.id)

    response = client.get(
        "/api/v1/admin/overview",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 401
    assert "inactive" in response.json()["detail"].lower()


def test_admin_overview_unauthorized_for_suspended_admin(test_db_session, client):
    suspended_admin = create_user(test_db_session, "suspended_admin@example.com", role="admin", account_status="suspended")
    token = create_access_token(suspended_admin.id)

    response = client.get(
        "/api/v1/admin/overview",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 401
    assert "suspended" in response.json()["detail"].lower()


def test_admin_overview_unauthenticated(client):
    response = client.get("/api/v1/admin/overview")
    assert response.status_code == 401


# ===========================================================================
# 2. Admin User Listing & Filtering (/api/v1/admin/users)
# ===========================================================================

def test_list_admin_users_pagination_bounds_validation(test_db_session, client):
    admin = create_user(test_db_session, "admin_user@trelonlabs.com", role="admin")
    token = create_access_token(admin.id)

    # limit < 1
    res1 = client.get(
        "/api/v1/admin/users?limit=0",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res1.status_code == 422

    # limit > 100
    res2 = client.get(
        "/api/v1/admin/users?limit=101",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res2.status_code == 422

    # offset < 0
    res3 = client.get(
        "/api/v1/admin/users?offset=-1",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res3.status_code == 422


def test_list_admin_users_filtering_by_role_and_status(test_db_session, client):
    admin = create_user(test_db_session, "primary_admin@trelonlabs.com", role="admin")
    create_user(test_db_session, "alice@customer.com", role="customer", account_status="active")
    create_user(test_db_session, "bob@customer.com", role="customer", account_status="suspended")

    token = create_access_token(admin.id)

    # Filter by role=customer
    res_cust = client.get(
        "/api/v1/admin/users?role=customer",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res_cust.status_code == 200
    data_cust = res_cust.json()
    assert data_cust["total"] == 2
    assert all(item["role"] == "customer" for item in data_cust["items"])

    # Filter by account_status=suspended
    res_susp = client.get(
        "/api/v1/admin/users?account_status=suspended",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res_susp.status_code == 200
    data_susp = res_susp.json()
    assert data_susp["total"] == 1
    assert data_susp["items"][0]["email"] == "bob@customer.com"
    assert data_susp["items"][0]["suspension_reason"] == "Terms violation"


def test_list_admin_users_safe_search_and_escaping(test_db_session, client):
    admin = create_user(test_db_session, "search_admin@trelonlabs.com", role="admin")
    create_user(test_db_session, "test_100%_special@example.com", role="customer")
    create_user(test_db_session, "other_user@example.com", role="customer")

    token = create_access_token(admin.id)

    # Search exact substring with percent symbol
    res = client.get(
        "/api/v1/admin/users?search=100%",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["total"] == 1
    assert data["items"][0]["email"] == "test_100%_special@example.com"


def test_list_admin_users_no_sensitive_fields_leaked(test_db_session, client):
    admin = create_user(test_db_session, "privacy_admin@trelonlabs.com", role="admin")
    user = create_user(test_db_session, "oauth_linked@example.com", role="customer", has_password=False)

    # Link OAuth account
    oauth_acc = UserOAuthAccountDB(
        id=str(uuid4()),
        user_id=user.id,
        provider="google",
        provider_user_id="google-sub-987654321",
        email=user.email,
    )
    test_db_session.add(oauth_acc)
    test_db_session.commit()

    token = create_access_token(admin.id)
    res = client.get(
        "/api/v1/admin/users",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    data = res.json()

    for item in data["items"]:
        # Ensure sensitive fields are absent
        assert "password_hash" not in item
        assert "password" not in item
        assert "provider_user_id" not in item
        assert "token" not in item
        assert "secret" not in item
        # Verify safe metadata
        assert "has_password" in item
        assert "oauth_providers" in item

    # Check OAuth providers list for the oauth_linked user
    oauth_item = next(it for it in data["items"] if it["id"] == user.id)
    assert oauth_item["has_password"] is False
    assert oauth_item["oauth_providers"] == ["google"]


# ===========================================================================
# 3. Single User Lookup (/api/v1/admin/users/{user_id})
# ===========================================================================

def test_get_admin_user_by_id_success(test_db_session, client):
    admin = create_user(test_db_session, "lookup_admin@trelonlabs.com", role="admin")
    target = create_user(test_db_session, "target_user@example.com", role="customer")

    token = create_access_token(admin.id)
    res = client.get(
        f"/api/v1/admin/users/{target.id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["id"] == target.id
    assert data["email"] == target.email
    assert data["role"] == "customer"
    assert "password_hash" not in data


def test_get_admin_user_by_id_not_found(test_db_session, client):
    admin = create_user(test_db_session, "lookup_admin2@trelonlabs.com", role="admin")
    token = create_access_token(admin.id)

    res = client.get(
        f"/api/v1/admin/users/{uuid4()}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 404
    assert "not found" in res.json()["detail"].lower()


# ===========================================================================
# 4. Audit Log Listing (/api/v1/admin/audit-logs)
# ===========================================================================

def test_list_admin_audit_logs_success_and_filtering(test_db_session, client):
    admin = create_user(test_db_session, "audit_viewer@trelonlabs.com", role="admin")
    target1 = create_user(test_db_session, "target1@example.com", role="customer")
    target2 = create_user(test_db_session, "target2@example.com", role="customer")

    log1 = create_audit_log(test_db_session, admin.id, action="admin.provision_role", target_user_id=target1.id)
    log2 = create_audit_log(test_db_session, admin.id, action="admin.demote_role", target_user_id=target2.id)

    token = create_access_token(admin.id)

    # 1. List all
    res_all = client.get(
        "/api/v1/admin/audit-logs",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res_all.status_code == 200
    data_all = res_all.json()
    assert data_all["total"] >= 2
    assert data_all["items"][0]["admin_user_id"] == admin.id

    # 2. Filter by action
    res_filter = client.get(
        "/api/v1/admin/audit-logs?action=admin.provision_role",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res_filter.status_code == 200
    data_filter = res_filter.json()
    assert data_filter["total"] == 1
    assert data_filter["items"][0]["action"] == "admin.provision_role"
    assert data_filter["items"][0]["target_user_id"] == target1.id


def test_customer_cannot_access_audit_logs(test_db_session, client):
    customer = create_user(test_db_session, "snooping_customer@example.com", role="customer")
    token = create_access_token(customer.id)

    res = client.get(
        "/api/v1/admin/audit-logs",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 403
    assert res.json()["detail"] == "Administrator access required."


# ===========================================================================
# 5. Admin Video Jobs Management (/api/v1/admin/video-jobs)
# ===========================================================================

def test_list_admin_video_jobs_success_and_filtering(test_db_session, client):
    admin = create_user(test_db_session, "job_admin@trelonlabs.com", role="admin")
    cust1 = create_user(test_db_session, "cust1_jobs@example.com", role="customer")
    cust2 = create_user(test_db_session, "cust2_jobs@example.com", role="customer")
    token = create_access_token(admin.id)
    now = datetime.now(timezone.utc)

    # Create job 1: completed, fal-ai, wan2.2, cust1
    j1 = VideoJobDB(
        id=str(uuid4()),
        user_id=cust1.id,
        prompt="Secret private prompt 1",
        provider="fal-ai",
        model="wan2.2",
        status="completed",
        duration_seconds=5,
        output_path="/storage/outputs/video1.mp4",
        error=None,
        created_at=now,
    )
    # Create job 2: failed, replicate, luma, cust2
    j2 = VideoJobDB(
        id=str(uuid4()),
        user_id=cust2.id,
        prompt="Secret private prompt 2",
        provider="replicate",
        model="luma-ray",
        status="failed",
        duration_seconds=5,
        error="Resource quota exceeded",
        created_at=now,
    )
    test_db_session.add_all([j1, j2])
    test_db_session.commit()

    # 1. List all jobs
    res = client.get("/api/v1/admin/video-jobs", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    data = res.json()
    assert data["total"] == 2
    assert len(data["items"]) == 2

    # Verify no private customer prompt or media URLs leaked
    for item in data["items"]:
        assert "prompt" not in item
        assert "output_path" not in item
        assert "image_path" not in item
        assert "generation_settings" not in item

    # 2. Filter by status=failed
    res_failed = client.get("/api/v1/admin/video-jobs?status=failed", headers={"Authorization": f"Bearer {token}"})
    assert res_failed.status_code == 200
    data_failed = res_failed.json()
    assert data_failed["total"] == 1
    assert data_failed["items"][0]["id"] == j2.id
    assert data_failed["items"][0]["error"] == "Resource quota exceeded"

    # 3. Filter by provider=fal-ai
    res_prov = client.get("/api/v1/admin/video-jobs?provider=fal-ai", headers={"Authorization": f"Bearer {token}"})
    assert res_prov.status_code == 200
    assert res_prov.json()["total"] == 1
    assert res_prov.json()["items"][0]["id"] == j1.id

    # 4. Filter by customer ID
    res_user = client.get(f"/api/v1/admin/video-jobs?user_id={cust1.id}", headers={"Authorization": f"Bearer {token}"})
    assert res_user.status_code == 200
    assert res_user.json()["total"] == 1
    assert res_user.json()["items"][0]["id"] == j1.id


def test_get_admin_video_job_by_id_success_and_not_found(test_db_session, client):
    admin = create_user(test_db_session, "job_detail_admin@trelonlabs.com", role="admin")
    cust = create_user(test_db_session, "cust_detail@example.com", role="customer")
    token = create_access_token(admin.id)
    now = datetime.now(timezone.utc)

    job = VideoJobDB(
        id=str(uuid4()),
        user_id=cust.id,
        prompt="Highly sensitive prompt that must never leak",
        provider="fal-ai",
        model="wan2.2",
        status="failed",
        duration_seconds=5,
        output_path="/storage/outputs/video_secret.mp4",
        error="Provider timeout after 60s",
        latency_ms=60000,
        provider_request_id="req_987654",
        created_at=now,
    )
    test_db_session.add(job)
    test_db_session.commit()

    # Success
    res = client.get(f"/api/v1/admin/video-jobs/{job.id}", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    data = res.json()
    assert data["id"] == job.id
    assert data["user_id"] == cust.id
    assert data["provider"] == "fal-ai"
    assert data["model"] == "wan2.2"
    assert data["status"] == "failed"
    assert data["error"] == "Provider timeout after 60s"
    assert data["latency_ms"] == 60000
    assert data["provider_request_id"] == "req_987654"
    # Ensure sensitive fields are excluded
    assert "prompt" not in data
    assert "output_path" not in data
    assert "image_path" not in data
    assert "generation_settings" not in data

    # Not found
    res_404 = client.get(f"/api/v1/admin/video-jobs/{uuid4()}", headers={"Authorization": f"Bearer {token}"})
    assert res_404.status_code == 404
    assert "not found" in res_404.json()["detail"].lower()


def test_admin_video_jobs_forbidden_for_customers(test_db_session, client):
    customer = create_user(test_db_session, "customer_attacker@example.com", role="customer")
    token = create_access_token(customer.id)

    res_list = client.get("/api/v1/admin/video-jobs", headers={"Authorization": f"Bearer {token}"})
    assert res_list.status_code == 403

    res_detail = client.get(f"/api/v1/admin/video-jobs/{uuid4()}", headers={"Authorization": f"Bearer {token}"})
    assert res_detail.status_code == 403


def test_list_admin_video_jobs_sanitizes_errors_and_preserves_db_records(test_db_session, client):
    """
    Validates that /api/v1/admin/video-jobs redacts API keys, Bearer tokens, and signed URL
    parameters from error messages while preserving non-secret error context and leaving
    the underlying database record completely unaltered.
    """
    admin = create_user(test_db_session, "sanitize_list_admin@trelonlabs.com", role="admin")
    cust = create_user(test_db_session, "cust_sanitize_list@example.com", role="customer")
    token = create_access_token(admin.id)
    now = datetime.now(timezone.utc)

    raw_error_1 = (
        "Provider upstream error: invalid key sk-proj-1234567890abcdef1234567890abcdef with "
        'Authorization: Bearer my_secret_token_12345'
    )
    raw_error_2 = (
        "Failed to download input image from "
        "https://test-bucket.s3.us-west-2.amazonaws.com/inputs/face.png?"
        "AWSAccessKeyId=AKIAIOSFODNN7EXAMPLE&Signature=vjbyPxybdZaNmGa%2ByT272YEAiv4%3D&Expires=1141889120: "
        "HTTP 403 Forbidden"
    )

    j1 = VideoJobDB(
        id=str(uuid4()),
        user_id=cust.id,
        prompt="Safe test prompt 1",
        provider="fal-ai",
        model="wan2.2",
        status="failed",
        duration_seconds=5,
        error=raw_error_1,
        created_at=now,
    )
    j2 = VideoJobDB(
        id=str(uuid4()),
        user_id=cust.id,
        prompt="Safe test prompt 2",
        provider="replicate",
        model="luma-ray",
        status="failed",
        duration_seconds=5,
        error=raw_error_2,
        created_at=now,
    )
    test_db_session.add_all([j1, j2])
    test_db_session.commit()

    # Query the admin API
    res = client.get("/api/v1/admin/video-jobs?status=failed", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    data = res.json()
    assert data["total"] == 2

    # Map items by id
    items_by_id = {item["id"]: item for item in data["items"]}

    # Verify Job 1 sanitization
    item1 = items_by_id[j1.id]
    assert "sk-proj-" not in item1["error"]
    assert "my_secret_token_12345" not in item1["error"]
    assert "Provider upstream error: invalid key [REDACTED] with Authorization: Bearer [REDACTED]" in item1["error"]

    # Verify Job 2 sanitization
    item2 = items_by_id[j2.id]
    assert "AKIAIOSFODNN7EXAMPLE" not in item2["error"]
    assert "vjbyPxybdZaNmGa" not in item2["error"]
    assert "https://test-bucket.s3.us-west-2.amazonaws.com/inputs/face.png?[REDACTED]: HTTP 403 Forbidden" in item2["error"]

    # Verify underlying stored database records are unchanged (read-only behavior)
    test_db_session.expire_all()
    db_j1 = test_db_session.get(VideoJobDB, j1.id)
    db_j2 = test_db_session.get(VideoJobDB, j2.id)
    assert db_j1.error == raw_error_1
    assert db_j2.error == raw_error_2


def test_get_admin_video_job_by_id_sanitizes_diagnostics_and_preserves_db_records(test_db_session, client):
    """
    Validates that /api/v1/admin/video-jobs/{job_id} redacts secrets from both
    error diagnostics and provider_request_id while keeping the stored record untouched.
    """
    admin = create_user(test_db_session, "sanitize_detail_admin@trelonlabs.com", role="admin")
    cust = create_user(test_db_session, "cust_sanitize_detail@example.com", role="customer")
    token = create_access_token(admin.id)
    now = datetime.now(timezone.utc)

    raw_error = (
        "GCS upload failure for "
        "https://storage.googleapis.com/test-assets/output.mp4?"
        "X-Goog-Algorithm=GOOG4-RSA-SHA256&X-Goog-Credential=sa%40proj.iam.gserviceaccount.com&"
        "X-Goog-Signature=abcdef1234567890&X-Goog-Expires=3600 - "
        "apiKey: 'secret_fal_key_99999'"
    )
    raw_provider_req_id = "req_fal_12345?token=secret_req_token_77777"

    job = VideoJobDB(
        id=str(uuid4()),
        user_id=cust.id,
        prompt="Safe test prompt detail",
        provider="fal-ai",
        model="wan2.2",
        status="failed",
        duration_seconds=5,
        error=raw_error,
        provider_request_id=raw_provider_req_id,
        created_at=now,
    )
    test_db_session.add(job)
    test_db_session.commit()

    res = client.get(f"/api/v1/admin/video-jobs/{job.id}", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    data = res.json()

    # Verify error field sanitization
    assert "abcdef1234567890" not in data["error"]
    assert "sa%40proj.iam.gserviceaccount.com" not in data["error"]
    assert "secret_fal_key_99999" not in data["error"]
    assert "https://storage.googleapis.com/test-assets/output.mp4?[REDACTED]" in data["error"]
    assert "apiKey: '[REDACTED]'" in data["error"]

    # Verify provider_request_id sanitization
    assert "secret_req_token_77777" not in data["provider_request_id"]
    assert "token=[REDACTED]" in data["provider_request_id"]
    assert "req_fal_12345" in data["provider_request_id"]

    # Verify underlying stored database records are unchanged
    test_db_session.expire_all()
    db_job = test_db_session.get(VideoJobDB, job.id)
    assert db_job.error == raw_error
    assert db_job.provider_request_id == raw_provider_req_id


def test_get_admin_overview_sanitizes_failed_jobs(test_db_session, client):
    """
    Validates that /api/v1/admin/overview redacts secrets from recent_failed_jobs.
    """
    admin = create_user(test_db_session, "sanitize_overview_admin@trelonlabs.com", role="admin")
    cust = create_user(test_db_session, "cust_overview@example.com", role="customer")
    token = create_access_token(admin.id)
    now = datetime.now(timezone.utc)

    raw_error = "Failure calling provider with token r8_1234567890abcdef1234567890"
    job = VideoJobDB(
        id=str(uuid4()),
        user_id=cust.id,
        prompt="Prompt overview",
        provider="replicate",
        model="luma-ray",
        status="failed",
        duration_seconds=5,
        error=raw_error,
        created_at=now,
    )
    test_db_session.add(job)
    test_db_session.commit()

    res = client.get("/api/v1/admin/overview", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    data = res.json()

    failed_item = next((item for item in data["recent_failed_jobs"] if item["id"] == job.id), None)
    assert failed_item is not None
    assert "r8_" not in failed_item["error"]
    assert "Failure calling provider with token [REDACTED]" == failed_item["error"]

