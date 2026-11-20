import concurrent.futures
from datetime import datetime, timezone, timedelta
from decimal import Decimal
import io
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.api.app import app
from backend.auth.dependencies import get_current_user
from backend.auth.jwt import create_access_token
from backend.auth.password import hash_password
from backend.config import settings
from backend.database.connection import Base, get_db
from backend.database.models import (
    ModelPricingDB,
    PlanDB,
    UserCreditAccountDB,
    UserDB,
    UserSubscriptionDB,
    VideoJobDB,
)
from backend.services.video_creation_service import VideoCreationService
from backend.api.errors import VideoConcurrencyLimitExceeded

TEXT_MODEL = "fal-ai/wan-25-preview/text-to-video"
IMAGE_MODEL = "fal-ai/kling-video/v2.5-turbo/pro/image-to-video"

RESTRICTED_COST_FIELDS = {
    "estimated_cost_usd",
    "actual_cost_usd",
    "pricing_source",
    "customer_value_usd",
    "provider_usage_quantity",
    "provider_usage_unit",
    "estimated_cost_usd_micros",
    "actual_cost_usd_micros",
    "provider_request_id",
}


@pytest.fixture
def test_setup(tmp_path):
    settings.JWT_SECRET_KEY = "test-jwt-secret-concurrency-key-for-testing"
    settings.FAL_KEY = "test-fal-key"
    settings.OUTPUT_DIR = str(tmp_path / "outputs")

    db_path = tmp_path / "concurrency_test.db"
    test_engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False, "timeout": 30.0},
    )
    Base.metadata.create_all(bind=test_engine)
    TestingSessionLocal = sessionmaker(
        autocommit=False, autoflush=False, bind=test_engine
    )

    seed_session = TestingSessionLocal()

    pricing = ModelPricingDB(
        id="pricing-wan-t2v",
        provider="fal",
        model=TEXT_MODEL,
        input_type="text",
        output_type="video",
        billing_unit="second",
        billing_quantity=1,
        generation_mode="text-to-video",
        currency="USD",
        source="Test configured pricing",
        pricing_parameters={
            "rates": {
                "480p": 50000,
                "720p": 100000,
                "1080p": 150000,
            },
        },
        price_usd_micros=100000,
        is_active=True,
    )
    pricing_i2v = ModelPricingDB(
        id="pricing-kling-i2v",
        provider="fal",
        model=IMAGE_MODEL,
        input_type="image",
        output_type="video",
        billing_unit="second",
        billing_quantity=1,
        generation_mode="image-to-video",
        currency="USD",
        source="Test configured pricing",
        pricing_parameters={},
        price_usd_micros=70000,
        is_active=True,
    )
    seed_session.add(pricing)
    seed_session.add(pricing_i2v)

    # Seed Plans: Starter (500 credits -> limit 1), Creator (2000 credits -> limit 2), Pro (5000 credits -> limit 3)
    plan_starter = PlanDB(
        id="plan-starter",
        name="Starter",
        monthly_credits=500,
        price_cents=1000,
        is_active=True,
    )
    plan_creator = PlanDB(
        id="plan-creator",
        name="Creator",
        monthly_credits=2000,
        price_cents=3000,
        is_active=True,
    )
    plan_pro = PlanDB(
        id="plan-pro",
        name="Pro",
        monthly_credits=5000,
        price_cents=6000,
        is_active=True,
    )
    seed_session.add(plan_starter)
    seed_session.add(plan_creator)
    seed_session.add(plan_pro)

    now = datetime.now(timezone.utc)

    # User 1: Free / unsubscribed -> Concurrency limit = 1
    user1 = UserDB(
        id="user-free",
        email="free@prismxp.ai",
        password_hash=hash_password("Pass123!"),
        is_active=True,
    )
    acc1 = UserCreditAccountDB(
        user_id="user-free",
        balance_microcredits=200000,
    )
    seed_session.add(user1)
    seed_session.add(acc1)

    # User 2: Creator subscriber -> Concurrency limit = 2
    user2 = UserDB(
        id="user-creator",
        email="creator@prismxp.ai",
        password_hash=hash_password("Pass123!"),
        is_active=True,
    )
    acc2 = UserCreditAccountDB(
        user_id="user-creator",
        balance_microcredits=500000,
    )
    sub2 = UserSubscriptionDB(
        id="sub-creator",
        user_id="user-creator",
        plan_id="plan-creator",
        status="active",
        started_at=now,
        current_period_start=now,
        current_period_end=now + timedelta(days=30),
    )
    seed_session.add(user2)
    seed_session.add(acc2)
    seed_session.add(sub2)

    # User 3: Pro subscriber -> Concurrency limit = 3
    user3 = UserDB(
        id="user-pro",
        email="pro@prismxp.ai",
        password_hash=hash_password("Pass123!"),
        is_active=True,
    )
    acc3 = UserCreditAccountDB(
        user_id="user-pro",
        balance_microcredits=1000000,
    )
    sub3 = UserSubscriptionDB(
        id="sub-pro",
        user_id="user-pro",
        plan_id="plan-pro",
        status="active",
        started_at=now,
        current_period_start=now,
        current_period_end=now + timedelta(days=30),
    )
    seed_session.add(user3)
    seed_session.add(acc3)
    seed_session.add(sub3)

    seed_session.commit()
    seed_session.close()

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db

    token_user1 = create_access_token("user-free")
    token_user2 = create_access_token("user-creator")
    token_user3 = create_access_token("user-pro")

    with TestClient(app) as client:
        yield {
            "client": client,
            "session_factory": TestingSessionLocal,
            "token_user1": token_user1,
            "token_user2": token_user2,
            "token_user3": token_user3,
        }

    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=test_engine)
    test_engine.dispose()


class TestVideoConcurrencyLimits:
    def test_concurrency_endpoint_requires_auth(self, test_setup):
        client = test_setup["client"]
        response = client.get("/api/v1/videos/concurrency")
        assert response.status_code == 401

    def test_default_concurrency_limit_for_free_user(self, test_setup):
        client = test_setup["client"]
        token = test_setup["token_user1"]
        headers = {"Authorization": f"Bearer {token}"}

        response = client.get("/api/v1/videos/concurrency", headers=headers)
        assert response.status_code == 200
        data = response.json()
        assert data["concurrency_limit"] == 1
        assert data["active_jobs"] == 0

        for field in RESTRICTED_COST_FIELDS:
            assert field not in data

    def test_first_job_succeeds_second_job_blocked_with_429(self, test_setup):
        client = test_setup["client"]
        token = test_setup["token_user1"]
        headers = {"Authorization": f"Bearer {token}"}

        # 1. Create first job -> Should succeed
        job_payload = {
            "prompt": "Cyberpunk city night",
            "provider": "fal",
            "model": TEXT_MODEL,
            "duration_seconds": 5,
            "resolution": "720p",
            "aspect_ratio": "16:9",
        }
        res1 = client.post("/api/v1/videos", json=job_payload, headers=headers)
        assert res1.status_code == 200
        job1 = res1.json()
        assert job1["status"] == "queued"

        # Check concurrency endpoint shows 1 active job
        concurrency_res = client.get("/api/v1/videos/concurrency", headers=headers)
        assert concurrency_res.status_code == 200
        assert concurrency_res.json()["active_jobs"] == 1
        assert concurrency_res.json()["concurrency_limit"] == 1

        # 2. Attempt second job while first is queued -> MUST return HTTP 429
        res2 = client.post("/api/v1/videos", json=job_payload, headers=headers)
        assert res2.status_code == 429
        error_data = res2.json()
        assert "limit of 1 active video generation" in error_data["detail"].lower()
        # Ensure no internal cost leakage in 429 error message
        for field in RESTRICTED_COST_FIELDS:
            assert field not in error_data["detail"].lower()

    def test_job_in_processing_state_blocks_new_generation(self, test_setup):
        client = test_setup["client"]
        token = test_setup["token_user1"]
        session_factory = test_setup["session_factory"]
        headers = {"Authorization": f"Bearer {token}"}

        # Create job
        job_payload = {
            "prompt": "Serene mountain landscape",
            "provider": "fal",
            "model": TEXT_MODEL,
            "duration_seconds": 5,
            "resolution": "720p",
            "aspect_ratio": "16:9",
        }
        res1 = client.post("/api/v1/videos", json=job_payload, headers=headers)
        assert res1.status_code == 200
        job_id = res1.json()["job_id"]

        # Simulate worker moving job to "processing"
        db = session_factory()
        db_job = db.get(VideoJobDB, job_id)
        assert db_job is not None
        db_job.status = "processing"
        db.commit()
        db.close()

        # Second job attempt must still be blocked by 429
        res2 = client.post("/api/v1/videos", json=job_payload, headers=headers)
        assert res2.status_code == 429

    def test_completed_job_releases_concurrency_capacity(self, test_setup):
        client = test_setup["client"]
        token = test_setup["token_user1"]
        session_factory = test_setup["session_factory"]
        headers = {"Authorization": f"Bearer {token}"}

        # Create job
        job_payload = {
            "prompt": "Ocean waves at sunrise",
            "provider": "fal",
            "model": TEXT_MODEL,
            "duration_seconds": 5,
            "resolution": "720p",
            "aspect_ratio": "16:9",
        }
        res1 = client.post("/api/v1/videos", json=job_payload, headers=headers)
        assert res1.status_code == 200
        job_id = res1.json()["job_id"]

        # Complete job
        db = session_factory()
        db_job = db.get(VideoJobDB, job_id)
        assert db_job is not None
        db_job.status = "completed"
        db.commit()
        db.close()

        # Concurrency check shows 0 active jobs
        concurrency_res = client.get("/api/v1/videos/concurrency", headers=headers)
        assert concurrency_res.json()["active_jobs"] == 0

        # Subsequent job creation must now succeed
        res2 = client.post("/api/v1/videos", json=job_payload, headers=headers)
        assert res2.status_code == 200
        assert res2.json()["job_id"] != job_id

    def test_failed_job_releases_concurrency_capacity(self, test_setup):
        client = test_setup["client"]
        token = test_setup["token_user1"]
        session_factory = test_setup["session_factory"]
        headers = {"Authorization": f"Bearer {token}"}

        job_payload = {
            "prompt": "Galaxy spinning slowly",
            "provider": "fal",
            "model": TEXT_MODEL,
            "duration_seconds": 5,
            "resolution": "720p",
            "aspect_ratio": "16:9",
        }
        res1 = client.post("/api/v1/videos", json=job_payload, headers=headers)
        assert res1.status_code == 200
        job_id = res1.json()["job_id"]

        # Mark job failed
        db = session_factory()
        db_job = db.get(VideoJobDB, job_id)
        assert db_job is not None
        db_job.status = "failed"
        db.commit()
        db.close()

        # Subsequent job must succeed
        res2 = client.post("/api/v1/videos", json=job_payload, headers=headers)
        assert res2.status_code == 200

    def test_cancelled_job_releases_concurrency_capacity(self, test_setup):
        client = test_setup["client"]
        token = test_setup["token_user1"]
        headers = {"Authorization": f"Bearer {token}"}

        job_payload = {
            "prompt": "Fireflies in twilight",
            "provider": "fal",
            "model": TEXT_MODEL,
            "duration_seconds": 5,
            "resolution": "720p",
            "aspect_ratio": "16:9",
        }
        res1 = client.post("/api/v1/videos", json=job_payload, headers=headers)
        assert res1.status_code == 200
        job_id = res1.json()["job_id"]

        # Cancel job via API
        cancel_res = client.post(f"/api/v1/videos/{job_id}/cancel", headers=headers)
        assert cancel_res.status_code == 200
        assert cancel_res.json()["status"] == "cancelled"

        # Concurrency capacity is immediately restored
        concurrency_res = client.get("/api/v1/videos/concurrency", headers=headers)
        assert concurrency_res.json()["active_jobs"] == 0

        res2 = client.post("/api/v1/videos", json=job_payload, headers=headers)
        assert res2.status_code == 200

    def test_image_to_video_enforces_concurrency(self, test_setup):
        client = test_setup["client"]
        token = test_setup["token_user1"]
        headers = {"Authorization": f"Bearer {token}"}

        # Create active text-to-video job first
        job_payload = {
            "prompt": "Autumn forest leaves falling",
            "provider": "fal",
            "model": TEXT_MODEL,
            "duration_seconds": 5,
            "resolution": "720p",
            "aspect_ratio": "16:9",
        }
        res1 = client.post("/api/v1/videos", json=job_payload, headers=headers)
        assert res1.status_code == 200

        # Attempt Image-to-Video generation while active job exists
        fake_png = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15c4\x00\x00\x00\rIDATx\x9cc\xf8\xff\xff?\x00\x05\xfe\x02\xfe\xa76\x81\xa4\x00\x00\x00\x00IEND\xaeB`\x82"
        files = {"image": ("test.png", io.BytesIO(fake_png), "image/png")}
        data = {
            "prompt": "Animate this painting",
            "provider": "fal",
            "model": IMAGE_MODEL,
            "duration_seconds": "5",
        }
        res_i2v = client.post(
            "/api/v1/videos/image-to-video",
            data=data,
            files=files,
            headers=headers,
        )
        assert res_i2v.status_code == 429
        assert "limit of 1 active video generation" in res_i2v.json()["detail"].lower()

    def test_creator_tier_allows_two_concurrent_jobs(self, test_setup):
        client = test_setup["client"]
        token = test_setup["token_user2"]  # Creator user
        headers = {"Authorization": f"Bearer {token}"}

        # Check concurrency info
        concurrency_res = client.get("/api/v1/videos/concurrency", headers=headers)
        assert concurrency_res.status_code == 200
        assert concurrency_res.json()["concurrency_limit"] == 2
        assert concurrency_res.json()["active_jobs"] == 0

        job_payload = {
            "prompt": "Creator video test",
            "provider": "fal",
            "model": TEXT_MODEL,
            "duration_seconds": 5,
            "resolution": "720p",
            "aspect_ratio": "16:9",
        }

        # Job 1 -> Success
        res1 = client.post("/api/v1/videos", json=job_payload, headers=headers)
        assert res1.status_code == 200

        # Job 2 -> Success (2 of 2 slots)
        res2 = client.post("/api/v1/videos", json=job_payload, headers=headers)
        assert res2.status_code == 200

        concurrency_res2 = client.get("/api/v1/videos/concurrency", headers=headers)
        assert concurrency_res2.json()["active_jobs"] == 2

        # Job 3 -> Blocked with 429
        res3 = client.post("/api/v1/videos", json=job_payload, headers=headers)
        assert res3.status_code == 429
        assert "limit of 2 active video generation" in res3.json()["detail"].lower()

    def test_pro_tier_allows_three_concurrent_jobs(self, test_setup):
        client = test_setup["client"]
        token = test_setup["token_user3"]  # Pro user
        headers = {"Authorization": f"Bearer {token}"}

        concurrency_res = client.get("/api/v1/videos/concurrency", headers=headers)
        assert concurrency_res.status_code == 200
        assert concurrency_res.json()["concurrency_limit"] == 3

        job_payload = {
            "prompt": "Pro studio test",
            "provider": "fal",
            "model": TEXT_MODEL,
            "duration_seconds": 5,
            "resolution": "720p",
            "aspect_ratio": "16:9",
        }

        # Job 1, 2, 3 succeed
        for _ in range(3):
            res = client.post("/api/v1/videos", json=job_payload, headers=headers)
            assert res.status_code == 200

        # 4th job blocked with 429
        res4 = client.post("/api/v1/videos", json=job_payload, headers=headers)
        assert res4.status_code == 429
        assert "limit of 3 active video generation" in res4.json()["detail"].lower()

    def test_tenant_isolation_concurrency(self, test_setup):
        client = test_setup["client"]
        token1 = test_setup["token_user1"]
        token2 = test_setup["token_user2"]

        # User 1 creates 1 active job -> reached limit of 1
        job_payload = {
            "prompt": "Isolated job",
            "provider": "fal",
            "model": TEXT_MODEL,
            "duration_seconds": 5,
            "resolution": "720p",
            "aspect_ratio": "16:9",
        }
        res1 = client.post(
            "/api/v1/videos",
            json=job_payload,
            headers={"Authorization": f"Bearer {token1}"},
        )
        assert res1.status_code == 200

        # User 2 is independent and must NOT be blocked by User 1's active job
        res2 = client.post(
            "/api/v1/videos",
            json=job_payload,
            headers={"Authorization": f"Bearer {token2}"},
        )
        assert res2.status_code == 200

    def test_simultaneous_race_condition_cannot_bypass_limit(self, test_setup):
        client = test_setup["client"]
        token = test_setup["token_user1"]
        headers = {"Authorization": f"Bearer {token}"}

        # User-free limit is 1. We fire 5 simultaneous creation requests via client.
        job_payload = {
            "prompt": "Simultaneous race test",
            "provider": "fal",
            "model": TEXT_MODEL,
            "duration_seconds": 5,
            "resolution": "720p",
            "aspect_ratio": "16:9",
        }

        results = []
        statuses = []

        def send_request():
            res = client.post("/api/v1/videos", json=job_payload, headers=headers)
            return res.status_code

        with concurrent.futures.ThreadPoolExecutor(max_workers=5) as executor:
            futures = [executor.submit(send_request) for _ in range(5)]
            for fut in concurrent.futures.as_completed(futures):
                code = fut.result()
                statuses.append(code)

        # Exactly 1 request should have succeeded (200) and the remaining 4 should have returned 429
        assert statuses.count(200) == 1, f"Expected exactly 1 success (200), got {statuses}"
        assert statuses.count(429) == 4, f"Expected 4 throttled (429), got {statuses}"
