import pytest
from datetime import datetime, timezone, timedelta
from fastapi.testclient import TestClient

from backend.api.app import app
from backend.auth.dependencies import get_current_user
from backend.database.connection import get_db
from backend.database.models import (
    CreditLedgerEntryDB,
    PlanDB,
    UserCreditAccountDB,
    UserDB,
    VideoJobDB,
)

RESTRICTED_COST_FIELDS = [
    "estimated_cost_usd_micros",
    "actual_cost_usd_micros",
    "estimated_cost_usd",
    "actual_cost_usd",
    "cost_status",
    "provider_request_id",
    "provider_usage_quantity",
    "provider_usage_unit",
    "customer_value_usd",
    "pricing_source",
]


@pytest.fixture
def dashboard_fixture(db):
    user_a = UserDB(
        id="user-a-uuid",
        email="user_a@example.com",
        password_hash="hash_a",
        is_active=True,
    )
    user_b = UserDB(
        id="user-b-uuid",
        email="user_b@example.com",
        password_hash="hash_b",
        is_active=True,
    )
    db.add_all([user_a, user_b])
    db.flush()

    # Credit accounts
    db.add_all([
        UserCreditAccountDB(user_id=user_a.id, balance_microcredits=5000),
        UserCreditAccountDB(user_id=user_b.id, balance_microcredits=10000),
    ])

    now = datetime.now(timezone.utc)

    # User A videos (3 jobs with timestamps 1 hour apart)
    job_a1 = VideoJobDB(
        id="job-a1",
        user_id=user_a.id,
        prompt="A serene mountain lake at sunrise",
        provider="fal",
        model="fal-ai/wan-25-preview",
        status="completed",
        duration_seconds=5,
        output_path="outputs/job-a1.mp4",
        created_at=now - timedelta(hours=3),
        estimated_cost_usd_micros=120000,
        actual_cost_usd_micros=110000,
        cost_status="final",
        provider_request_id="req-fal-12345",
    )
    job_a2 = VideoJobDB(
        id="job-a2",
        user_id=user_a.id,
        prompt="Futuristic city with flying cars",
        provider="fal",
        model="fal-ai/wan-25-preview",
        status="processing",
        duration_seconds=10,
        created_at=now - timedelta(hours=2),
        estimated_cost_usd_micros=240000,
        cost_status="estimated",
        provider_request_id="req-fal-67890",
    )
    job_a3 = VideoJobDB(
        id="job-a3",
        user_id=user_a.id,
        prompt="Ocean waves crashing onto cliffs",
        provider="fal",
        model="fal-ai/wan-25-preview",
        status="queued",
        duration_seconds=5,
        created_at=now - timedelta(hours=1),
        estimated_cost_usd_micros=120000,
        cost_status="estimated",
    )

    # User B video (should never be seen by User A)
    job_b1 = VideoJobDB(
        id="job-b1",
        user_id=user_b.id,
        prompt="Confidential secret user B video",
        provider="fal",
        model="fal-ai/wan-25-preview",
        status="completed",
        duration_seconds=5,
        created_at=now,
        estimated_cost_usd_micros=120000,
        provider_request_id="req-secret-b",
    )

    db.add_all([job_a1, job_a2, job_a3, job_b1])

    # User A credit ledger entries
    ledger_a1 = CreditLedgerEntryDB(
        id="ledger-a1",
        user_id=user_a.id,
        amount_microcredits=10000,
        entry_type="subscription",
        reference_id="sub-123",
        description="Pro Plan monthly credits",
        created_at=now - timedelta(hours=3),
    )
    ledger_a2 = CreditLedgerEntryDB(
        id="ledger-a2",
        user_id=user_a.id,
        amount_microcredits=-5000,
        entry_type="generation",
        reference_id=job_a1.id,
        description="Charged for video generation",
        created_at=now - timedelta(hours=2),
    )

    # User B credit ledger entry
    ledger_b1 = CreditLedgerEntryDB(
        id="ledger-b1",
        user_id=user_b.id,
        amount_microcredits=50000,
        entry_type="subscription",
        reference_id="sub-456",
        description="Enterprise credits",
        created_at=now - timedelta(hours=1),
    )

    db.add_all([ledger_a1, ledger_a2, ledger_b1])

    # Subscription Plans (active and inactive)
    plan_starter = PlanDB(
        id="plan-starter",
        name="Starter",
        monthly_credits=500,
        price_cents=1000,
        is_active=True,
    )
    plan_pro = PlanDB(
        id="plan-pro",
        name="Pro",
        monthly_credits=2000,
        price_cents=3500,
        is_active=True,
    )
    plan_deprecated = PlanDB(
        id="plan-legacy",
        name="Legacy Plan",
        monthly_credits=100,
        price_cents=500,
        is_active=False,
    )

    db.add_all([plan_starter, plan_pro, plan_deprecated])
    db.commit()

    return user_a, user_b, db


def test_videos_endpoint_requires_auth():
    with TestClient(app) as client:
        response = client.get("/api/v1/videos")
        assert response.status_code == 401


def test_videos_endpoint_tenant_isolation_and_order(dashboard_fixture):
    user_a, user_b, db = dashboard_fixture

    def override_get_db():
        yield db

    def override_get_current_user():
        return user_a

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = override_get_current_user

    try:
        with TestClient(app) as client:
            response = client.get("/api/v1/videos")
            assert response.status_code == 200
            jobs = response.json()

            # Must return 3 jobs for user_a and NEVER job_b1
            assert len(jobs) == 3
            job_ids = [j["job_id"] for j in jobs]
            assert "job-b1" not in job_ids
            # Newest-first ordering: job_a3 (1 hr ago), job_a2 (2 hrs ago), job_a1 (3 hrs ago)
            assert job_ids == ["job-a3", "job-a2", "job-a1"]

            # Total count header
            assert response.headers.get("X-Total-Count") == "3"

            # Strict omission of internal provider cost fields
            for job in jobs:
                for field in RESTRICTED_COST_FIELDS:
                    assert field not in job, f"Leaked internal field '{field}' in customer video response"
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_current_user, None)


def test_videos_endpoint_pagination(dashboard_fixture):
    user_a, _, db = dashboard_fixture

    def override_get_db():
        yield db

    def override_get_current_user():
        return user_a

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = override_get_current_user

    try:
        with TestClient(app) as client:
            # Page 1: limit 2, offset 0 -> returns job-a3, job-a2
            res1 = client.get("/api/v1/videos?limit=2&offset=0")
            assert res1.status_code == 200
            page1 = res1.json()
            assert len(page1) == 2
            assert page1[0]["job_id"] == "job-a3"
            assert page1[1]["job_id"] == "job-a2"
            assert res1.headers.get("X-Total-Count") == "3"

            # Page 2: limit 2, offset 2 -> returns job-a1
            res2 = client.get("/api/v1/videos?limit=2&offset=2")
            assert res2.status_code == 200
            page2 = res2.json()
            assert len(page2) == 1
            assert page2[0]["job_id"] == "job-a1"
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_current_user, None)


def test_credit_ledger_endpoint_requires_auth():
    with TestClient(app) as client:
        response = client.get("/api/v1/credits/ledger")
        assert response.status_code == 401


def test_credit_ledger_tenant_isolation_and_sanitization(dashboard_fixture):
    user_a, user_b, db = dashboard_fixture

    def override_get_db():
        yield db

    def override_get_current_user():
        return user_a

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = override_get_current_user

    try:
        with TestClient(app) as client:
            response = client.get("/api/v1/credits/ledger")
            assert response.status_code == 200
            entries = response.json()

            # Must contain User A's 2 entries and NEVER User B's entry
            assert len(entries) == 2
            entry_ids = [e["id"] for e in entries]
            assert "ledger-b1" not in entry_ids
            # Newest-first ordering: ledger-a2 (2 hrs ago), ledger-a1 (3 hrs ago)
            assert entry_ids == ["ledger-a2", "ledger-a1"]

            # Check conversions and fields
            # ledger-a2 was -5000 microcredits = -50.0 credits
            assert entries[0]["amount_credits"] == -50.0
            assert entries[0]["amount_microcredits"] == -5000
            assert entries[0]["entry_type"] == "generation"
            assert entries[0]["reference_id"] == "job-a1"

            # ledger-a1 was 10000 microcredits = 100.0 credits
            assert entries[1]["amount_credits"] == 100.0
            assert entries[1]["amount_microcredits"] == 10000
            assert entries[1]["entry_type"] == "subscription"

            assert response.headers.get("X-Total-Count") == "2"

            # Negative assertion on internal fields
            for entry in entries:
                for field in RESTRICTED_COST_FIELDS:
                    assert field not in entry
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_current_user, None)


def test_credit_ledger_pagination(dashboard_fixture):
    user_a, _, db = dashboard_fixture

    def override_get_db():
        yield db

    def override_get_current_user():
        return user_a

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = override_get_current_user

    try:
        with TestClient(app) as client:
            res1 = client.get("/api/v1/credits/ledger?limit=1&offset=0")
            assert res1.status_code == 200
            assert len(res1.json()) == 1
            assert res1.json()[0]["id"] == "ledger-a2"

            res2 = client.get("/api/v1/credits/ledger?limit=1&offset=1")
            assert res2.status_code == 200
            assert len(res2.json()) == 1
            assert res2.json()[0]["id"] == "ledger-a1"
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_current_user, None)


def test_plans_endpoint(dashboard_fixture):
    _, _, db = dashboard_fixture

    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(app) as client:
            response = client.get("/api/v1/plans")
            assert response.status_code == 200
            plans = response.json()

            # Must contain active plans only, ordered by monthly_credits asc
            assert len(plans) == 2
            assert plans[0]["name"] == "Starter"
            assert plans[0]["monthly_credits"] == 500
            assert plans[0]["price_cents"] == 1000
            assert plans[0]["price_usd"] == 10.0

            assert plans[1]["name"] == "Pro"
            assert plans[1]["monthly_credits"] == 2000
            assert plans[1]["price_cents"] == 3500
            assert plans[1]["price_usd"] == 35.0

            # Inactive plan legacy must NOT be included
            plan_names = [p["name"] for p in plans]
            assert "Legacy Plan" not in plan_names

            for p in plans:
                for field in RESTRICTED_COST_FIELDS:
                    assert field not in p
    finally:
        app.dependency_overrides.pop(get_db, None)
