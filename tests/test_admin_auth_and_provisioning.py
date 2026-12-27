import pytest
import threading
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from backend.auth.dependencies import (
    get_current_user,
    require_admin_user,
    require_superadmin_user,
)
from backend.auth.jwt import create_access_token
from backend.auth.password import hash_password, verify_password
from backend.database.connection import Base, get_db
from backend.database.models import AdminAuditLogDB, UserDB, UserOAuthAccountDB
from backend.services.admin_provisioning_service import (
    AdminProvisioningError,
    AdminProvisioningService,
)


# ---------------------------------------------------------------------------
# Test FastAPI Application with Admin & Protected Routes
# ---------------------------------------------------------------------------
sample_app = FastAPI()


@sample_app.get("/api/v1/customer/profile")
def customer_profile(user: UserDB = Depends(get_current_user)):
    return {"user_id": user.id, "email": user.email, "role": user.role}


@sample_app.get("/api/v1/admin/dashboard")
def admin_dashboard(admin: UserDB = Depends(require_admin_user)):
    return {
        "admin_id": admin.id,
        "email": admin.email,
        "role": admin.role,
        "status": admin.account_status,
    }


@sample_app.get("/api/v1/admin/super-settings")
def superadmin_settings(superadmin: UserDB = Depends(require_superadmin_user)):
    return {
        "superadmin_id": superadmin.id,
        "email": superadmin.email,
        "role": superadmin.role,
    }


# ---------------------------------------------------------------------------
# Isolated Database Fixture
# ---------------------------------------------------------------------------
@pytest.fixture
def test_db_session():
    """
    Creates an isolated in-memory SQLite database instance for testing.
    Initializes all 11 tables matching the current Alembic schema head.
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

    # Override get_db dependency in test app
    def override_get_db():
        try:
            yield session
        finally:
            pass

    sample_app.dependency_overrides[get_db] = override_get_db

    try:
        yield session
    finally:
        session.close()
        sample_app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture
def client(test_db_session):
    return TestClient(sample_app)


# ---------------------------------------------------------------------------
# Helper function to create users with precise roles & statuses
# ---------------------------------------------------------------------------
def create_test_user(
    db: Session,
    email: str,
    role: str = "customer",
    account_status: str = "active",
    is_active: bool = True,
) -> UserDB:
    now = datetime.now(timezone.utc)
    user = UserDB(
        id=str(uuid4()),
        email=email,
        password_hash=hash_password("ValidPassword123!"),
        is_active=is_active,
        role=role,
        account_status=account_status,
        suspension_reason="Violation of terms" if account_status == "suspended" else None,
        created_at=now,
        updated_at=now,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


# ===========================================================================
# 1. Authorization Tests
# ===========================================================================

def test_admin_authorization_valid(test_db_session, client):
    admin = create_test_user(test_db_session, "admin@trelonlabs.com", role="admin")
    token = create_access_token(admin.id)

    response = client.get(
        "/api/v1/admin/dashboard",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["admin_id"] == admin.id
    assert data["role"] == "admin"
    assert data["status"] == "active"


def test_superadmin_authorization_valid(test_db_session, client):
    superadmin = create_test_user(test_db_session, "superadmin@trelonlabs.com", role="superadmin")
    token = create_access_token(superadmin.id)

    # Superadmin can access standard admin endpoints
    res_admin = client.get(
        "/api/v1/admin/dashboard",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res_admin.status_code == 200

    # Superadmin can access superadmin-specific endpoints
    res_super = client.get(
        "/api/v1/admin/super-settings",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res_super.status_code == 200
    assert res_super.json()["role"] == "superadmin"


def test_customer_access_denied_with_403(test_db_session, client):
    customer = create_test_user(test_db_session, "customer@trelonlabs.com", role="customer")
    token = create_access_token(customer.id)

    # Customer accessing admin route receives 403 Forbidden
    response = client.get(
        "/api/v1/admin/dashboard",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "Administrator access required."

    # But customer accessing customer route succeeds
    cust_res = client.get(
        "/api/v1/customer/profile",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert cust_res.status_code == 200
    assert cust_res.json()["role"] == "customer"


def test_standard_admin_denied_superadmin_endpoint_with_403(test_db_session, client):
    admin = create_test_user(test_db_session, "standard_admin@trelonlabs.com", role="admin")
    token = create_access_token(admin.id)

    response = client.get(
        "/api/v1/admin/super-settings",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "Superadministrator access required."


def test_admin_endpoint_missing_token_returns_401(client):
    response = client.get("/api/v1/admin/dashboard")
    assert response.status_code == 401


def test_admin_endpoint_invalid_token_returns_401(client):
    response = client.get(
        "/api/v1/admin/dashboard",
        headers={"Authorization": "Bearer invalid_garbage_token_123"},
    )
    assert response.status_code == 401
    assert "Invalid or expired" in response.json()["detail"]


def test_inactive_admin_denied_with_401(test_db_session, client):
    inactive_admin = create_test_user(
        test_db_session,
        "inactive_admin@trelonlabs.com",
        role="admin",
        is_active=False,
    )
    token = create_access_token(inactive_admin.id)

    response = client.get(
        "/api/v1/admin/dashboard",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "User account is inactive."


def test_suspended_admin_denied_with_401(test_db_session, client):
    suspended_admin = create_test_user(
        test_db_session,
        "suspended_admin@trelonlabs.com",
        role="admin",
        account_status="suspended",
    )
    token = create_access_token(suspended_admin.id)

    response = client.get(
        "/api/v1/admin/dashboard",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "User account is suspended."


# ===========================================================================
# 2. Provisioning Service & Lockout Safeguard Tests
# ===========================================================================

def test_provisioning_requires_explicit_confirmation(test_db_session):
    customer = create_test_user(test_db_session, "unconfirmed@example.com")
    service = AdminProvisioningService(test_db_session)

    with pytest.raises(AdminProvisioningError) as exc_info:
        service.promote_to_admin(customer.email, role="admin", confirm=False)

    assert "Explicit confirmation" in str(exc_info.value)
    assert customer.role == "customer"


def test_provisioning_nonexistent_user_rejected(test_db_session):
    service = AdminProvisioningService(test_db_session)

    with pytest.raises(AdminProvisioningError) as exc_info:
        service.promote_to_admin("does_not_exist@example.com", role="admin", confirm=True)

    assert "does not exist" in str(exc_info.value)


def test_provisioning_inactive_account_rejected(test_db_session):
    inactive = create_test_user(
        test_db_session,
        "inactive_candidate@example.com",
        is_active=False,
    )
    service = AdminProvisioningService(test_db_session)

    with pytest.raises(AdminProvisioningError) as exc_info:
        service.promote_to_admin(inactive.email, role="admin", confirm=True)

    assert "account is not active" in str(exc_info.value)


def test_provisioning_already_assigned_role_rejected(test_db_session):
    admin = create_test_user(test_db_session, "existing_admin@example.com", role="admin")
    service = AdminProvisioningService(test_db_session)

    with pytest.raises(AdminProvisioningError) as exc_info:
        service.promote_to_admin(admin.email, role="admin", confirm=True)

    assert "already has the 'admin' role" in str(exc_info.value)


def test_provisioning_success_and_truthful_audit_log(test_db_session):
    customer = create_test_user(test_db_session, "promote_me@example.com")
    service = AdminProvisioningService(test_db_session)

    promoted = service.promote_to_admin(
        email=customer.email,
        role="admin",
        operator_id=None,  # CLI bootstrap
        confirm=True,
    )

    assert promoted.role == "admin"

    # Verify audit log record
    logs = list(test_db_session.query(AdminAuditLogDB).filter_by(target_user_id=customer.id).all())
    assert len(logs) == 1
    log = logs[0]
    assert log.admin_user_id == "system:cli_provisioning"
    assert log.action == "admin.provision_role"
    assert log.outcome == "success"
    assert log.details["previous_role"] == "customer"
    assert log.details["new_role"] == "admin"
    assert log.details["channel"] == "cli"


def test_lockout_safeguard_prevents_demoting_last_active_admin(test_db_session):
    sole_admin = create_test_user(test_db_session, "sole_admin@example.com", role="admin")
    service = AdminProvisioningService(test_db_session)

    with pytest.raises(AdminProvisioningError) as exc_info:
        service.demote_to_customer(sole_admin.email, confirm=True)

    assert "Cannot demote the last remaining active administrator" in str(exc_info.value)
    assert sole_admin.role == "admin"


def test_lockout_safeguard_prevents_self_demotion(test_db_session):
    admin1 = create_test_user(test_db_session, "admin1@example.com", role="admin")
    create_test_user(test_db_session, "admin2@example.com", role="admin")
    service = AdminProvisioningService(test_db_session)

    with pytest.raises(AdminProvisioningError) as exc_info:
        service.demote_to_customer(
            email=admin1.email,
            operator_id=admin1.id,  # self-demoting
            confirm=True,
        )

    assert "Self-demotion is strictly prohibited" in str(exc_info.value)
    assert admin1.role == "admin"


def test_demote_admin_succeeds_when_another_active_admin_exists(test_db_session):
    admin1 = create_test_user(test_db_session, "admin_one@example.com", role="admin")
    admin2 = create_test_user(test_db_session, "admin_two@example.com", role="admin")
    service = AdminProvisioningService(test_db_session)

    # Admin 2 demotes Admin 1
    demoted = service.demote_to_customer(
        email=admin1.email,
        operator_id=admin2.id,
        confirm=True,
    )

    assert demoted.role == "customer"

    # Verify audit log
    logs = list(test_db_session.query(AdminAuditLogDB).filter_by(target_user_id=admin1.id).all())
    assert len(logs) == 1
    assert logs[0].admin_user_id == admin2.id
    assert logs[0].action == "admin.demote_role"
    assert logs[0].details["new_role"] == "customer"


def test_concurrent_last_admin_demotion_prevention(test_db_session):
    admin1 = create_test_user(test_db_session, "concurrent_admin1@example.com", role="admin")
    admin2 = create_test_user(test_db_session, "concurrent_admin2@example.com", role="admin")

    engine = test_db_session.get_bind()
    ThreadSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    results = []
    errors = []

    def worker(email, target_admin_id):
        session = ThreadSession()
        try:
            service = AdminProvisioningService(session)
            operator_id = admin2.id if target_admin_id == admin1.id else admin1.id
            demoted = service.demote_to_customer(email, operator_id=operator_id, confirm=True)
            results.append(demoted.email)
        except AdminProvisioningError as e:
            errors.append(str(e))
        finally:
            session.close()

    t1 = threading.Thread(target=worker, args=(admin1.email, admin1.id))
    t2 = threading.Thread(target=worker, args=(admin2.email, admin2.id))

    t1.start()
    t2.start()
    t1.join()
    t2.join()

    # Exactly one demotion must succeed, and the other must be rejected by the lockout safeguard
    assert len(results) == 1
    assert len(errors) == 1
    assert "Cannot demote the last remaining active administrator" in errors[0]

    # Verify that in test_db_session, exactly 1 active administrator remains
    test_db_session.expire_all()
    service = AdminProvisioningService(test_db_session)
    assert service.count_active_administrators() == 1


def test_audit_write_failure_rolls_back_role_change(test_db_session):
    customer = create_test_user(test_db_session, "rollback_candidate@example.com")
    service = AdminProvisioningService(test_db_session)

    # Mock commit to fail during write
    original_commit = test_db_session.commit

    def failing_commit():
        raise RuntimeError("Simulated I/O or DB commit failure during audit logging")

    test_db_session.commit = failing_commit
    try:
        with pytest.raises(AdminProvisioningError) as exc_info:
            service.promote_to_admin(customer.email, role="admin", confirm=True)
        assert "Database error during admin promotion" in str(exc_info.value)
    finally:
        test_db_session.commit = original_commit

    # Verify rollback: user remains a customer
    test_db_session.rollback()
    test_db_session.refresh(customer)
    assert customer.role == "customer"

    # Verify no audit log was committed
    logs = list(test_db_session.query(AdminAuditLogDB).filter_by(target_user_id=customer.id).all())
    assert len(logs) == 0


def test_oauth_only_admin_authentication(test_db_session, client):
    # Create OAuth-only user (password_hash is None)
    now = datetime.now(timezone.utc)
    oauth_user = UserDB(
        id=str(uuid4()),
        email="oauth_admin@example.com",
        password_hash=None,
        is_active=True,
        role="customer",
        account_status="active",
        created_at=now,
        updated_at=now,
    )
    test_db_session.add(oauth_user)
    test_db_session.commit()
    test_db_session.refresh(oauth_user)

    # Promote to admin
    service = AdminProvisioningService(test_db_session)
    service.promote_to_admin(oauth_user.email, role="admin", confirm=True)

    # Issue access token (as done by OAuth callback)
    token = create_access_token(oauth_user.id)

    # Admin access succeeds with OAuth-generated JWT
    res = client.get(
        "/api/v1/admin/dashboard",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    assert res.json()["role"] == "admin"
    assert res.json()["admin_id"] == oauth_user.id


def test_set_initial_password_success_and_preservation(test_db_session):
    now = datetime.now(timezone.utc)
    user = UserDB(
        id=str(uuid4()),
        email="oauth_candidate@example.com",
        password_hash=None,
        is_active=True,
        role="customer",
        account_status="active",
        created_at=now,
        updated_at=now,
    )
    oauth_acc = UserOAuthAccountDB(
        id=str(uuid4()),
        user_id=user.id,
        provider="google",
        provider_user_id="google_123456",
        email=user.email,
        created_at=now,
        updated_at=now,
    )
    test_db_session.add(user)
    test_db_session.add(oauth_acc)
    test_db_session.commit()
    test_db_session.refresh(user)

    service = AdminProvisioningService(test_db_session)
    updated = service.set_initial_password(
        email=user.email,
        password="ValidPassword2026!",
        confirm=True,
    )

    # 1. Password hash set and valid Argon2 verification
    assert updated.password_hash is not None
    assert verify_password("ValidPassword2026!", updated.password_hash) is True
    assert verify_password("WrongPassword123!", updated.password_hash) is False

    # 2. Preservation of current role (remains customer)
    assert updated.role == "customer"

    # 3. Preservation of linked OAuth identity
    linked_oauth = test_db_session.query(UserOAuthAccountDB).filter_by(user_id=user.id).first()
    assert linked_oauth is not None
    assert linked_oauth.provider == "google"
    assert linked_oauth.provider_user_id == "google_123456"

    # 4. Audit trail truthful and strictly free of secret/hash leakage
    audit = test_db_session.query(AdminAuditLogDB).filter_by(target_user_id=user.id).first()
    assert audit is not None
    assert audit.action == "admin.set_password"
    assert audit.admin_user_id == "system:cli_provisioning"
    assert audit.outcome == "success"
    # Never leak password or hash in audit details
    assert "ValidPassword2026!" not in str(audit.details)
    assert audit.details.get("has_password") is True
    assert "password_hash" not in audit.details


def test_set_initial_password_rejection_when_password_exists(test_db_session):
    now = datetime.now(timezone.utc)
    original_hash = hash_password("ExistingSecret123!")
    user = UserDB(
        id=str(uuid4()),
        email="has_password@example.com",
        password_hash=original_hash,
        is_active=True,
        role="customer",
        account_status="active",
        created_at=now,
        updated_at=now,
    )
    test_db_session.add(user)
    test_db_session.commit()

    service = AdminProvisioningService(test_db_session)
    with pytest.raises(AdminProvisioningError) as exc_info:
        service.set_initial_password(
            email="has_password@example.com",
            password="NewPassword456!",
            confirm=True,
        )
    assert "already has a password configured" in str(exc_info.value)

    # Password remains the original one
    test_db_session.refresh(user)
    assert user.password_hash == original_hash
    assert verify_password("ExistingSecret123!", user.password_hash) is True


def test_set_initial_password_missing_or_inactive_accounts(test_db_session):
    now = datetime.now(timezone.utc)
    inactive_user = UserDB(
        id=str(uuid4()),
        email="inactive_user@example.com",
        password_hash=None,
        is_active=False,
        role="customer",
        account_status="active",
        created_at=now,
        updated_at=now,
    )
    suspended_user = UserDB(
        id=str(uuid4()),
        email="suspended_user@example.com",
        password_hash=None,
        is_active=True,
        role="customer",
        account_status="suspended",
        created_at=now,
        updated_at=now,
    )
    test_db_session.add_all([inactive_user, suspended_user])
    test_db_session.commit()

    service = AdminProvisioningService(test_db_session)

    # Nonexistent
    with pytest.raises(AdminProvisioningError) as exc:
        service.set_initial_password("ghost@example.com", "Password123!", confirm=True)
    assert "does not exist" in str(exc.value)

    # Inactive
    with pytest.raises(AdminProvisioningError) as exc:
        service.set_initial_password("inactive_user@example.com", "Password123!", confirm=True)
    assert "account is not active" in str(exc.value)

    # Suspended
    with pytest.raises(AdminProvisioningError) as exc:
        service.set_initial_password("suspended_user@example.com", "Password123!", confirm=True)
    assert "account is not active" in str(exc.value)


def test_set_initial_password_confirmation_and_policy(test_db_session):
    now = datetime.now(timezone.utc)
    user = UserDB(
        id=str(uuid4()),
        email="policy_test@example.com",
        password_hash=None,
        is_active=True,
        role="customer",
        account_status="active",
        created_at=now,
        updated_at=now,
    )
    test_db_session.add(user)
    test_db_session.commit()

    service = AdminProvisioningService(test_db_session)

    # Missing confirm
    with pytest.raises(AdminProvisioningError) as exc:
        service.set_initial_password("policy_test@example.com", "ValidPassword123!", confirm=False)
    assert "Explicit confirmation" in str(exc.value)

    # Too short (< 8 chars)
    with pytest.raises(AdminProvisioningError) as exc:
        service.set_initial_password("policy_test@example.com", "short1", confirm=True)
    assert "at least 8 characters" in str(exc.value)

    # Empty
    with pytest.raises(AdminProvisioningError) as exc:
        service.set_initial_password("policy_test@example.com", "", confirm=True)
    assert "at least 8 characters" in str(exc.value)

    # Too long (> 128 chars)
    with pytest.raises(AdminProvisioningError) as exc:
        service.set_initial_password("policy_test@example.com", "a" * 129, confirm=True)
    assert "cannot exceed 128 characters" in str(exc.value)


def test_set_initial_password_audit_failure_rollback(test_db_session):
    now = datetime.now(timezone.utc)
    user = UserDB(
        id=str(uuid4()),
        email="rollback_user@example.com",
        password_hash=None,
        is_active=True,
        role="customer",
        account_status="active",
        created_at=now,
        updated_at=now,
    )
    test_db_session.add(user)
    test_db_session.commit()

    service = AdminProvisioningService(test_db_session)

    # Simulate database error during commit
    original_commit = test_db_session.commit

    def failing_commit():
        raise RuntimeError("Simulated database failure during audit commit")

    test_db_session.commit = failing_commit
    try:
        with pytest.raises(AdminProvisioningError) as exc:
            service.set_initial_password("rollback_user@example.com", "RollbackPassword123!", confirm=True)
        assert "Database error during password setup" in str(exc.value)
    finally:
        test_db_session.commit = original_commit

    # Verify rollback: user still has NO password
    test_db_session.rollback()
    test_db_session.refresh(user)
    assert user.password_hash is None

    # Verify zero audit records created
    logs = list(test_db_session.query(AdminAuditLogDB).filter_by(target_user_id=user.id).all())
    assert len(logs) == 0


def test_cli_set_initial_password_validation_and_sanitization():
    from scripts.provision_admin import get_safe_target_db

    safe_target = get_safe_target_db()
    assert safe_target is not None
    # Must never expose sensitive passwords or complete raw credentials
    assert "password" not in safe_target.lower() or "sqlite" in safe_target.lower()


def test_cli_set_initial_password_disallows_role_combination(test_db_session, monkeypatch):
    import sys
    from scripts.provision_admin import main

    monkeypatch.setattr("scripts.provision_admin.SessionLocal", lambda: test_db_session)
    monkeypatch.setattr(
        sys,
        "argv",
        ["provision_admin.py", "--email", "candidate@example.com", "--set-initial-password", "--role", "admin"],
    )
    exit_code = main()
    assert exit_code == 1


def test_cli_set_initial_password_mismatch_aborts(test_db_session, monkeypatch):
    import sys
    from scripts.provision_admin import main

    monkeypatch.setattr("scripts.provision_admin.SessionLocal", lambda: test_db_session)
    monkeypatch.setattr(
        sys,
        "argv",
        ["provision_admin.py", "--email", "candidate@example.com", "--set-initial-password", "--confirm"],
    )

    prompts = iter(["Password123!", "MismatchPassword999!"])
    monkeypatch.setattr("getpass.getpass", lambda prompt="": next(prompts))

    exit_code = main()
    assert exit_code == 1



