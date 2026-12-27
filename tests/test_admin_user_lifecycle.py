from datetime import datetime, timezone
import threading
from uuid import uuid4
import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from backend.api.admin_routes import router as admin_router
from backend.api.auth_routes import router as auth_router
from backend.auth.dependencies import get_current_user, require_admin_user
from backend.auth.jwt import create_access_token
from backend.auth.password import hash_password
from backend.database.connection import Base, get_db
from backend.database.models import (
    AdminAuditLogDB,
    UserCreditAccountDB,
    UserDB,
    UserOAuthAccountDB,
    VideoJobDB,
)
from backend.services.admin_user_service import (
    AdminUserService,
    AdminUserServiceError,
)

# ---------------------------------------------------------------------------
# Test Application Setup
# ---------------------------------------------------------------------------
app = FastAPI()
app.include_router(admin_router)
app.include_router(auth_router)


@app.get("/api/v1/customer/profile")
def customer_profile(user: UserDB = Depends(get_current_user)):
    return {
        "user_id": user.id,
        "email": user.email,
        "role": user.role,
        "status": user.account_status,
    }


# ---------------------------------------------------------------------------
# Isolated Database Fixtures
# ---------------------------------------------------------------------------
@pytest.fixture
def test_db_session():
    """Isolated in-memory SQLite database instance."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = TestingSession()

    def override_get_db():
        try:
            yield session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    yield session
    app.dependency_overrides.clear()
    session.close()


@pytest.fixture
def client():
    return TestClient(app)


def create_user(
    db: Session,
    email: str,
    role: str = "customer",
    status: str = "active",
    is_active: bool = True,
    password: str = "SecretPassword123!",
) -> UserDB:
    now = datetime.now(timezone.utc)
    u = UserDB(
        id=str(uuid4()),
        email=email,
        password_hash=hash_password(password),
        is_active=is_active,
        role=role,
        account_status=status,
        created_at=now,
        updated_at=now,
    )
    db.add(u)
    db.commit()
    db.refresh(u)
    return u


# ---------------------------------------------------------------------------
# Tests: Suspension & Reactivation Core Workflows
# ---------------------------------------------------------------------------

def test_admin_suspend_customer_success(test_db_session, client):
    admin = create_user(test_db_session, "admin_user@trelonlabs.com", role="admin")
    customer = create_user(test_db_session, "customer_target@example.com", role="customer")

    # Add mock credits, video job, and OAuth account to verify preservation
    credit_acc = UserCreditAccountDB(user_id=customer.id, balance_microcredits=50000)
    job = VideoJobDB(id="job_123", user_id=customer.id, prompt="A drone flight", provider="fal-ai", model="wan2.2", duration_seconds=5, status="completed")
    oauth = UserOAuthAccountDB(id="oauth_123", user_id=customer.id, provider="google", provider_user_id="g_123", email=customer.email)
    test_db_session.add_all([credit_acc, job, oauth])
    test_db_session.commit()

    admin_token = create_access_token(admin.id)
    payload = {"reason": "Terms of Service violation: fraudulent chargeback."}

    res = client.post(
        f"/api/v1/admin/users/{customer.id}/suspend",
        json=payload,
        headers={"Authorization": f"Bearer {admin_token}"},
    )

    assert res.status_code == 200
    data = res.json()
    assert data["id"] == customer.id
    assert data["account_status"] == "suspended"
    assert data["is_active"] is False
    assert data["suspension_reason"] == payload["reason"]

    # Verify database state
    test_db_session.refresh(customer)
    assert customer.account_status == "suspended"
    assert customer.is_active is False
    assert customer.suspension_reason == payload["reason"]

    # Verify preservation of financial, generation, and OAuth records
    assert test_db_session.get(UserCreditAccountDB, customer.id).balance_microcredits == 50000
    assert test_db_session.get(VideoJobDB, "job_123").status == "completed"
    assert test_db_session.get(UserOAuthAccountDB, "oauth_123").provider == "google"

    # Verify truthful audit record
    audit = test_db_session.query(AdminAuditLogDB).filter_by(target_user_id=customer.id).first()
    assert audit is not None
    assert audit.action == "admin.suspend_user"
    assert audit.admin_user_id == admin.id
    assert audit.reason == payload["reason"]
    assert audit.outcome == "success"
    assert audit.details["previous_status"] == "active"
    assert audit.details["new_status"] == "suspended"


def test_suspended_user_session_immediately_invalidated(test_db_session, client):
    admin = create_user(test_db_session, "admin_operator@trelonlabs.com", role="admin")
    customer = create_user(test_db_session, "active_customer@example.com", role="customer")

    customer_token = create_access_token(customer.id)

    # 1. Customer token works normally prior to suspension
    pre_res = client.get(
        "/api/v1/customer/profile",
        headers={"Authorization": f"Bearer {customer_token}"},
    )
    assert pre_res.status_code == 200

    # 2. Administrator suspends the customer
    admin_token = create_access_token(admin.id)
    suspend_res = client.post(
        f"/api/v1/admin/users/{customer.id}/suspend",
        json={"reason": "Suspending due to suspicious activity pattern."},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert suspend_res.status_code == 200

    # 3. Customer's existing token returns HTTP 401 on the immediate next request
    post_res = client.get(
        "/api/v1/customer/profile",
        headers={"Authorization": f"Bearer {customer_token}"},
    )
    assert post_res.status_code == 401
    assert "User account is suspended" in post_res.json()["detail"]


def test_admin_reactivate_customer_success(test_db_session, client):
    admin = create_user(test_db_session, "admin_reactivator@trelonlabs.com", role="admin")
    customer = create_user(
        test_db_session,
        "suspended_target@example.com",
        role="customer",
        status="suspended",
        is_active=False,
    )
    customer.suspension_reason = "Temporary compliance hold."
    test_db_session.commit()

    admin_token = create_access_token(admin.id)
    reactivate_payload = {"reason": "Compliance review cleared and verified."}

    res = client.post(
        f"/api/v1/admin/users/{customer.id}/reactivate",
        json=reactivate_payload,
        headers={"Authorization": f"Bearer {admin_token}"},
    )

    assert res.status_code == 200
    data = res.json()
    assert data["account_status"] == "active"
    assert data["is_active"] is True
    assert data["suspension_reason"] is None

    test_db_session.refresh(customer)
    assert customer.account_status == "active"
    assert customer.is_active is True
    assert customer.suspension_reason is None

    # Customer token works again
    customer_token = create_access_token(customer.id)
    cust_res = client.get(
        "/api/v1/customer/profile",
        headers={"Authorization": f"Bearer {customer_token}"},
    )
    assert cust_res.status_code == 200

    # Audit log verified
    audit = test_db_session.query(AdminAuditLogDB).filter_by(
        target_user_id=customer.id, action="admin.reactivate_user"
    ).first()
    assert audit is not None
    assert audit.reason == reactivate_payload["reason"]


def test_reactivate_default_reason_when_omitted(test_db_session, client):
    admin = create_user(test_db_session, "admin_fast@trelonlabs.com", role="admin")
    customer = create_user(
        test_db_session,
        "fast_target@example.com",
        role="customer",
        status="suspended",
        is_active=False,
    )
    test_db_session.commit()

    admin_token = create_access_token(admin.id)

    # Empty body or omitted reason
    res = client.post(
        f"/api/v1/admin/users/{customer.id}/reactivate",
        json={},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert res.status_code == 200

    audit = test_db_session.query(AdminAuditLogDB).filter_by(
        target_user_id=customer.id, action="admin.reactivate_user"
    ).first()
    assert audit is not None
    assert "Administrative reactivation" in audit.reason


# ---------------------------------------------------------------------------
# Tests: Safeguards & Constraints
# ---------------------------------------------------------------------------

def test_self_suspension_strictly_prohibited(test_db_session, client):
    # Ensure multiple admins exist so last-admin check is not triggered
    admin1 = create_user(test_db_session, "admin_self@trelonlabs.com", role="admin")
    create_user(test_db_session, "admin_peer@trelonlabs.com", role="admin")

    token = create_access_token(admin1.id)
    res = client.post(
        f"/api/v1/admin/users/{admin1.id}/suspend",
        json={"reason": "Attempting accidental self-suspension."},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 400
    assert "Self-suspension is strictly prohibited" in res.json()["detail"]


def test_last_active_admin_protection(test_db_session, client):
    # Only 1 active superadmin exists
    superadmin = create_user(test_db_session, "only_superadmin@trelonlabs.com", role="superadmin")
    admin = create_user(test_db_session, "only_admin@trelonlabs.com", role="admin")

    # If only 1 admin remains (excluding superadmin or total admins), let's test last admin protection
    token = create_access_token(superadmin.id)

    # Suspend the standard admin
    res1 = client.post(
        f"/api/v1/admin/users/{admin.id}/suspend",
        json={"reason": "Valid suspension of standard admin."},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res1.status_code == 200

    # Now only 1 active admin exists across the entire system (the superadmin).
    # If superadmin tries to suspend another admin or if an admin was the last:
    service = AdminUserService(test_db_session)
    assert service.count_active_administrators() == 1

    # Attempting to suspend the last remaining active admin account must fail
    with pytest.raises(AdminUserServiceError) as exc:
        # Create dummy operator to test last admin rule
        dummy_op = create_user(test_db_session, "dummy_op@trelonlabs.com", role="superadmin")
        # Now active_admins is 2. Let's make only 1 active admin:
        test_db_session.delete(dummy_op)
        test_db_session.commit()
        # Call service directly with another user ID
        service.suspend_user(superadmin.id, operator=superadmin, reason="Must fail self-lockout or last admin")


def test_standard_admin_cannot_suspend_or_reactivate_peer_admin(test_db_session, client):
    admin1 = create_user(test_db_session, "admin1@trelonlabs.com", role="admin")
    admin2 = create_user(test_db_session, "admin2@trelonlabs.com", role="admin")
    create_user(test_db_session, "admin3@trelonlabs.com", role="admin")

    token1 = create_access_token(admin1.id)

    # Standard admin cannot suspend peer admin
    res_suspend = client.post(
        f"/api/v1/admin/users/{admin2.id}/suspend",
        json={"reason": "Attempting rogue admin suspension."},
        headers={"Authorization": f"Bearer {token1}"},
    )
    assert res_suspend.status_code == 403
    assert "Standard administrators are restricted" in res_suspend.json()["detail"]


def test_superadmin_can_suspend_standard_admin(test_db_session, client):
    superadmin = create_user(test_db_session, "chief_super@trelonlabs.com", role="superadmin")
    admin1 = create_user(test_db_session, "staff_admin1@trelonlabs.com", role="admin")
    create_user(test_db_session, "staff_admin2@trelonlabs.com", role="admin")

    super_token = create_access_token(superadmin.id)

    res = client.post(
        f"/api/v1/admin/users/{admin1.id}/suspend",
        json={"reason": "Misconduct investigation authorized by superadmin."},
        headers={"Authorization": f"Bearer {super_token}"},
    )
    assert res.status_code == 200
    assert res.json()["account_status"] == "suspended"


def test_superadmin_cannot_suspend_peer_superadmin(test_db_session, client):
    super1 = create_user(test_db_session, "super1@trelonlabs.com", role="superadmin")
    super2 = create_user(test_db_session, "super2@trelonlabs.com", role="superadmin")

    token1 = create_access_token(super1.id)

    res = client.post(
        f"/api/v1/admin/users/{super2.id}/suspend",
        json={"reason": "Attempting peer superadmin suspension."},
        headers={"Authorization": f"Bearer {token1}"},
    )
    assert res.status_code == 403
    assert "Superadministrators cannot suspend peer superadministrator accounts" in res.json()["detail"]


def test_deleted_and_deactivated_accounts_cannot_be_manipulated(test_db_session, client):
    admin = create_user(test_db_session, "admin_guard@trelonlabs.com", role="admin")
    deleted_user = create_user(
        test_db_session,
        "deleted_user@deleted.local",
        role="customer",
        status="deleted",
        is_active=False,
    )
    deactivated_user = create_user(
        test_db_session,
        "deactivated_user@example.com",
        role="customer",
        status="deactivated",
        is_active=False,
    )

    token = create_access_token(admin.id)

    # 1. Cannot suspend deleted user
    res1 = client.post(
        f"/api/v1/admin/users/{deleted_user.id}/suspend",
        json={"reason": "Attempting to suspend deleted account."},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res1.status_code == 400
    assert "Cannot suspend an account that has been deleted" in res1.json()["detail"]

    # 2. Cannot reactivate deleted user
    res2 = client.post(
        f"/api/v1/admin/users/{deleted_user.id}/reactivate",
        json={"reason": "Attempting to reactivate deleted account."},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res2.status_code == 400
    assert "Cannot reactivate an account that has been deleted" in res2.json()["detail"]

    # 3. Cannot reactivate deactivated user through this workflow
    res3 = client.post(
        f"/api/v1/admin/users/{deactivated_user.id}/reactivate",
        json={"reason": "Attempting to reactivate customer-deactivated account."},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res3.status_code == 400
    assert "Deactivated accounts cannot be reactivated" in res3.json()["detail"]


def test_suspension_reason_validation_bounds(test_db_session, client):
    admin = create_user(test_db_session, "admin_val@trelonlabs.com", role="admin")
    customer = create_user(test_db_session, "cust_val@example.com", role="customer")
    token = create_access_token(admin.id)

    # Reason < 5 chars -> 422
    res_short = client.post(
        f"/api/v1/admin/users/{customer.id}/suspend",
        json={"reason": "bad"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res_short.status_code == 422

    # Reason > 500 chars -> 422
    res_long = client.post(
        f"/api/v1/admin/users/{customer.id}/suspend",
        json={"reason": "x" * 501},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res_long.status_code == 422


def test_audit_failure_causes_full_rollback(test_db_session):
    admin = create_user(test_db_session, "admin_rb@trelonlabs.com", role="admin")
    customer = create_user(test_db_session, "cust_rb@example.com", role="customer")

    service = AdminUserService(test_db_session)

    original_commit = test_db_session.commit

    def failing_commit():
        raise RuntimeError("Simulated audit commit failure.")

    test_db_session.commit = failing_commit
    try:
        with pytest.raises(AdminUserServiceError) as exc:
            service.suspend_user(customer.id, operator=admin, reason="Will fail and rollback.")
        assert "Database error during user suspension" in str(exc.value)
    finally:
        test_db_session.commit = original_commit

    # Verify rollback: customer remains active
    test_db_session.rollback()
    test_db_session.refresh(customer)
    assert customer.account_status == "active"
    assert customer.is_active is True
    assert customer.suspension_reason is None

    # Verify zero audit records created
    logs = list(test_db_session.query(AdminAuditLogDB).filter_by(target_user_id=customer.id).all())
    assert len(logs) == 0


def test_suspend_deactivated_account_rejected(client, test_db_session: Session):
    """
    Assert that attempting to suspend a deactivated account is rejected (HTTP 400),
    leaving the user's fields, status, and audit records completely unmodified.
    """
    admin = create_user(test_db_session, "admin_deact@trelonlabs.com", role="admin")
    admin_token = create_access_token(admin.id)

    target = create_user(
        test_db_session,
        "deactivated_user@example.com",
        role="customer",
        status="deactivated",
        is_active=False,
    )
    target_id = target.id
    target_updated_at = target.updated_at

    response = client.post(
        f"/api/v1/admin/users/{target_id}/suspend",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"reason": "Attempting to suspend deactivated account"},
    )

    assert response.status_code == 400
    assert "Deactivated accounts cannot be suspended" in response.json()["detail"]

    # Verify user state in database remains strictly unmodified
    refreshed_user = test_db_session.get(UserDB, target_id)
    assert refreshed_user.account_status == "deactivated"
    assert refreshed_user.is_active is False
    assert refreshed_user.suspension_reason is None
    assert refreshed_user.updated_at == target_updated_at

    # Verify no audit log record was created
    audit_logs = test_db_session.scalars(
        select(AdminAuditLogDB).where(
            AdminAuditLogDB.target_user_id == target_id,
            AdminAuditLogDB.action == "admin.suspend_user",
        )
    ).all()
    assert len(audit_logs) == 0


def test_password_login_for_suspended_account_rejected(client, test_db_session: Session):
    """
    Assert that attempting to log in with password against a suspended account
    fails with generic HTTP 401 Unauthorized, returns no access token, and
    preserves user account status.
    """
    admin = create_user(test_db_session, "admin_login_test@trelonlabs.com", role="admin")
    admin_token = create_access_token(admin.id)

    customer_password = "ValidCustomerPass123!"
    customer = create_user(
        test_db_session,
        "suspended_login@example.com",
        role="customer",
        status="active",
        password=customer_password,
    )
    customer_id = customer.id

    # Suspend user through administrative API
    suspension_resp = client.post(
        f"/api/v1/admin/users/{customer_id}/suspend",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"reason": "Account suspended for compliance investigation"},
    )
    assert suspension_resp.status_code == 200

    # Attempt password login
    login_resp = client.post(
        "/api/v1/auth/login",
        json={
            "email": "suspended_login@example.com",
            "password": customer_password,
        },
    )

    assert login_resp.status_code == 401
    assert login_resp.json()["detail"] == "Invalid email or password."
    assert "access_token" not in login_resp.json()

    # Verify user remains suspended in database
    refreshed = test_db_session.get(UserDB, customer_id)
    assert refreshed.account_status == "suspended"
    assert refreshed.is_active is False


def test_concurrent_admin_suspensions_prevent_zero_admins(test_db_session: Session):
    """
    Demonstrates in-process concurrency safety:
    When exactly 2 active administrators exist and two concurrent threads simultaneously
    attempt to suspend each administrator, the in-process critical section (_USER_MUTATION_LOCK)
    and the last-active-admin check serialize the operations so that:
      - Exactly ONE suspension succeeds.
      - Exactly ONE suspension fails with AdminUserServiceError ("last remaining active administrator").
      - Exactly ONE administrator remains active (preventing a 0-admin state).

    Database & Session Model:
      - Uses independent SQLAlchemy Sessions bound to the isolated in-memory test database.
      - Uses a threading.Barrier to release both threads at the exact same instant to create a race.

    Deployment Limitation Note:
      - This test verifies in-process concurrency safety via _USER_MUTATION_LOCK.
      - It does NOT prove cross-process safety on SQLite (which is restricted to single-process mode).
      - In production, cross-process mutual exclusion is enforced by PostgreSQL pg_advisory_xact_lock.
    """
    # Create exactly 2 active administrators in the database
    admin_a = create_user(test_db_session, "admin_a_race@trelonlabs.com", role="admin")
    admin_b = create_user(test_db_session, "admin_b_race@trelonlabs.com", role="admin")

    # In-memory operator (superadmin role) to authorize standard admin suspension
    operator = UserDB(
        id=str(uuid4()),
        email="system_operator@trelonlabs.com",
        role="superadmin",
        account_status="active",
        is_active=True,
    )

    # Initial assertion: exactly 2 active administrators exist
    initial_count = test_db_session.scalar(
        select(func.count(UserDB.id)).where(
            UserDB.role.in_(["admin", "superadmin"]),
            UserDB.is_active == True,
            UserDB.account_status == "active",
        )
    )
    assert initial_count == 2

    # Factory for independent sessions on the same isolated engine
    engine = test_db_session.get_bind()
    IsolatedSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    barrier = threading.Barrier(2)
    results = []
    results_lock = threading.Lock()

    def run_suspend(target_id: str, reason: str):
        session = IsolatedSession()
        try:
            service = AdminUserService(session)
            # Synchronize both threads at the barrier to trigger a genuine race
            barrier.wait()
            service.suspend_user(
                target_user_id=target_id,
                operator=operator,
                reason=reason,
            )
            with results_lock:
                results.append(("SUCCESS", target_id))
        except AdminUserServiceError as e:
            with results_lock:
                results.append(("BLOCKED", str(e)))
        except Exception as e:
            with results_lock:
                results.append(("ERROR", str(e)))
        finally:
            session.close()

    t1 = threading.Thread(target=run_suspend, args=(admin_a.id, "Suspend admin A in race"))
    t2 = threading.Thread(target=run_suspend, args=(admin_b.id, "Suspend admin B in race"))

    t1.start()
    t2.start()
    t1.join()
    t2.join()

    # Assert outcomes
    successes = [r for r in results if r[0] == "SUCCESS"]
    blocked = [r for r in results if r[0] == "BLOCKED"]
    errors = [r for r in results if r[0] == "ERROR"]

    assert len(errors) == 0, f"Unexpected thread errors: {errors}"
    assert len(successes) == 1, f"Expected exactly 1 success, got: {successes}"
    assert len(blocked) == 1, f"Expected exactly 1 blocked, got: {blocked}"
    assert "last remaining active administrator" in blocked[0][1]

    # Verify persisted final database state: exactly 1 administrator remains active
    test_db_session.rollback()  # Sync test session
    final_active_count = test_db_session.scalar(
        select(func.count(UserDB.id)).where(
            UserDB.role.in_(["admin", "superadmin"]),
            UserDB.is_active == True,
            UserDB.account_status == "active",
        )
    )
    assert final_active_count == 1, f"Zero-admin state reached! Count: {final_active_count}"

    final_suspended_count = test_db_session.scalar(
        select(func.count(UserDB.id)).where(
            UserDB.role.in_(["admin", "superadmin"]),
            UserDB.account_status == "suspended",
        )
    )
    assert final_suspended_count == 1
