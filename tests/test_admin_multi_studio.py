from datetime import datetime, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from backend.api.app import app
from backend.auth.jwt import create_access_token
from backend.auth.password import hash_password
from backend.config import settings
from backend.database.connection import Base, get_db
from backend.database.models import (
    AdminAuditLogDB,
    AudioJobDB,
    AvatarJobDB,
    ImageJobDB,
    UserDB,
)


@pytest.fixture
def test_db_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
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


def _create_user(db: Session, email: str, role: str = "customer") -> UserDB:
    now = datetime.now(timezone.utc)
    user = UserDB(
        id=str(uuid4()),
        email=email,
        password_hash=hash_password("ValidPassword123!"),
        is_active=True,
        role=role,
        account_status="active",
        created_at=now,
        updated_at=now,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _auth_headers(user: UserDB) -> dict[str, str]:
    token = create_access_token(user.id)
    return {"Authorization": f"Bearer {token}"}


def test_admin_overview_includes_studio_telemetry_and_launch_readiness(
    client: TestClient, test_db_session: Session, monkeypatch: pytest.MonkeyPatch
):
    admin = _create_user(test_db_session, "admin@trelon.test", role="admin")
    customer = _create_user(test_db_session, "creator@trelon.test", role="customer")
    now = datetime.now(timezone.utc)

    # Seed image, audio, and avatar jobs
    test_db_session.add(
        ImageJobDB(
            id=str(uuid4()),
            user_id=customer.id,
            provider="fal",
            model="flux-schnell",
            prompt="SECRET_IMAGE_PROMPT_DO_NOT_LEAK",
            aspect_ratio="1:1",
            num_images=2,
            status="completed",
            charged_credits_micros=200,
            actual_cost_usd_micros=6000,
            created_at=now,
            completed_at=now,
        )
    )
    test_db_session.add(
        AudioJobDB(
            id=str(uuid4()),
            user_id=customer.id,
            provider="sarvam",
            model="sarvam-bulbul",
            category="tts",
            prompt="SECRET_AUDIO_PROMPT_DO_NOT_LEAK",
            duration_seconds=15,
            status="completed",
            charged_credits_micros=100,
            actual_cost_usd_micros=1000,
            created_at=now,
            completed_at=now,
        )
    )
    test_db_session.add(
        AvatarJobDB(
            id=str(uuid4()),
            user_id=customer.id,
            provider="fal",
            model="kling-avatar-standard",
            input_mode="script",
            script="SECRET_AVATAR_SCRIPT_DO_NOT_LEAK",
            image_path="/tmp/private-face.png",
            resolution="720p",
            duration_seconds=10,
            status="failed",
            error="Upstream timeout",
            charged_credits_micros=0,
            actual_cost_usd_micros=0,
            created_at=now,
        )
    )
    test_db_session.commit()

    monkeypatch.setattr(settings, "FAL_KEY", "fal-secret-should-never-appear")
    monkeypatch.setattr(settings, "SARVAM_API_KEY", "sarvam-secret-should-never-appear")
    monkeypatch.setattr(settings, "RAZORPAY_KEY_ID", "rzp_live_1234567890")
    monkeypatch.setattr(settings, "RAZORPAY_KEY_SECRET", "rzp-secret-should-never-appear")
    monkeypatch.setattr(settings, "MAIL_USERNAME", "support@trelonlabs.com")
    monkeypatch.setattr(settings, "MAIL_PASSWORD", "mail-secret-should-never-appear")

    res = client.get("/api/v1/admin/overview", headers=_auth_headers(admin))
    assert res.status_code == 200, res.text
    body = res.json()

    # Verify multi-studio telemetry
    telemetry = body["studio_telemetry"]
    assert telemetry["image"]["total_jobs"] == 1
    assert telemetry["image"]["completed_jobs"] == 1
    assert telemetry["image"]["charged_credits"] == 2
    assert telemetry["image"]["provider_cost_usd"] == pytest.approx(0.006)

    assert telemetry["audio"]["total_jobs"] == 1
    assert telemetry["audio"]["completed_jobs"] == 1
    assert telemetry["audio"]["charged_credits"] == 1
    assert telemetry["audio"]["provider_cost_usd"] == pytest.approx(0.001)

    assert telemetry["avatar"]["total_jobs"] == 1
    assert telemetry["avatar"]["failed_jobs"] == 1

    # Verify launch readiness & zero secret leakage
    readiness = body["launch_readiness"]
    assert readiness["fal_configured"] is True
    assert readiness["sarvam_configured"] is True
    assert readiness["razorpay_mode"] == "live"
    assert readiness["mail_configured"] is True

    raw_text = res.text
    assert "fal-secret-should-never-appear" not in raw_text
    assert "sarvam-secret-should-never-appear" not in raw_text
    assert "rzp-secret-should-never-appear" not in raw_text
    assert "mail-secret-should-never-appear" not in raw_text
    assert "SECRET_IMAGE_PROMPT_DO_NOT_LEAK" not in raw_text
    assert "SECRET_AUDIO_PROMPT_DO_NOT_LEAK" not in raw_text
    assert "SECRET_AVATAR_SCRIPT_DO_NOT_LEAK" not in raw_text


def test_admin_media_jobs_endpoint_sanitized_and_rbac(
    client: TestClient, test_db_session: Session
):
    admin = _create_user(test_db_session, "admin2@trelon.test", role="admin")
    customer = _create_user(test_db_session, "customer2@trelon.test", role="customer")
    now = datetime.now(timezone.utc)

    test_db_session.add(
        ImageJobDB(
            id="img-job-1",
            user_id=customer.id,
            provider="fal",
            model="flux-schnell",
            prompt="PRIVATE_PROMPT_TEXT",
            aspect_ratio="16:9",
            num_images=1,
            status="completed",
            charged_credits_micros=100,
            actual_cost_usd_micros=3000,
            created_at=now,
        )
    )
    test_db_session.add(
        AudioJobDB(
            id="aud-job-1",
            user_id=customer.id,
            provider="sarvam",
            model="sarvam-bulbul",
            category="tts",
            prompt="PRIVATE_ODIA_TEXT",
            duration_seconds=12,
            status="completed",
            charged_credits_micros=100,
            actual_cost_usd_micros=1000,
            created_at=now,
        )
    )
    test_db_session.commit()

    # Customer is blocked
    forbidden = client.get(
        "/api/v1/admin/media-jobs?media_type=image",
        headers=_auth_headers(customer),
    )
    assert forbidden.status_code == 403

    # Admin gets sanitized image jobs
    img_res = client.get(
        "/api/v1/admin/media-jobs?media_type=image",
        headers=_auth_headers(admin),
    )
    assert img_res.status_code == 200
    img_data = img_res.json()
    assert img_data["total"] == 1
    assert img_data["items"][0]["id"] == "img-job-1"
    assert img_data["items"][0]["charged_credits"] == 1
    assert "PRIVATE_PROMPT_TEXT" not in img_res.text

    # Admin gets sanitized audio jobs
    aud_res = client.get(
        "/api/v1/admin/media-jobs?media_type=audio&status=completed",
        headers=_auth_headers(admin),
    )
    assert aud_res.status_code == 200
    aud_data = aud_res.json()
    assert aud_data["total"] == 1
    assert aud_data["items"][0]["id"] == "aud-job-1"
    assert "tts" in aud_data["items"][0]["detail_label"].lower()
    assert "PRIVATE_ODIA_TEXT" not in aud_res.text


def test_admin_grant_credits_audited_and_rbac(
    client: TestClient, test_db_session: Session
):
    admin = _create_user(test_db_session, "admin3@trelon.test", role="admin")
    customer = _create_user(test_db_session, "customer3@trelon.test", role="customer")

    # Customer cannot grant credits
    forbidden = client.post(
        f"/api/v1/admin/users/{customer.id}/grant-credits",
        json={"credits": 25, "reason": "Self grant attempt"},
        headers=_auth_headers(customer),
    )
    assert forbidden.status_code == 403

    # Admin grants 50 credits with audit reason
    res = client.post(
        f"/api/v1/admin/users/{customer.id}/grant-credits",
        json={"credits": 50, "reason": "VIP New Year 2027 bonus credits"},
        headers=_auth_headers(admin),
    )
    assert res.status_code == 200, res.text
    payload = res.json()
    assert payload["user_id"] == customer.id
    assert payload["granted_credits"] == 50
    assert payload["new_balance_credits"] == 50
    assert payload["audit_log_id"]

    # Verify immutable audit log entry exists
    audit = (
        test_db_session.query(AdminAuditLogDB)
        .filter(AdminAuditLogDB.id == payload["audit_log_id"])
        .first()
    )
    assert audit is not None
    assert audit.action == "admin.grant_credits"
    assert audit.admin_user_id == admin.id
    assert audit.target_user_id == customer.id
    assert audit.reason == "VIP New Year 2027 bonus credits"
