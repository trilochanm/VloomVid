from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4
import pytest
from fastapi.testclient import TestClient

from backend.api.app import app
from backend.auth.jwt import create_access_token
from backend.auth.password import hash_password
from backend.config import settings
from backend.database.connection import get_db
from backend.database.models import (
    CreditLedgerEntryDB,
    UserCreditAccountDB,
    UserDB,
    UserOAuthAccountDB,
    UserSubscriptionDB,
    VideoJobDB,
)
from backend.database.repository import CreditRepository, SubscriptionRepository, VideoJobRepository
from backend.database.user_repository import UserRepository
from backend.services.credit_service import CreditService


@pytest.fixture
def client(db):
    def override_get_db():
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()



def test_delete_account_password_user_success(client: TestClient, db, tmp_path, monkeypatch):
    """
    Verifies that a password-authenticated user can successfully delete their account.
    All personal identifying data, uploaded images, and generated videos are purged,
    while immutable credit ledger records and financial history are safely preserved.
    Subsequent authenticated requests are immediately rejected.
    """
    output_dir = tmp_path / "app_outputs"
    output_dir.mkdir(parents=True, exist_ok=True)
    uploads_dir = output_dir / "uploads"
    uploads_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(settings, "OUTPUT_DIR", str(output_dir))

    # 1. Create user with password
    user_repo = UserRepository(db)
    user_id = str(uuid4())
    email = f"delete-user-{uuid4().hex[:8]}@example.com"
    raw_password = "SecurePassword123!"
    user = user_repo.create(
        user_id=user_id,
        email=email,
        password_hash=hash_password(raw_password),
        is_active=True,
    )
    db.commit()

    # 2. Add credits and credit ledger history
    credit_repo = CreditRepository(db)
    credit_service = CreditService(db)
    credit_repo.create_account(user_id)
    entry1 = credit_repo.add_credits(
        user_id=user_id,
        amount_microcredits=5000,
        entry_type="purchase",
        description="Initial credit purchase",
    )
    db.commit()

    # 3. Create an active subscription
    sub_repo = SubscriptionRepository(db)
    now = datetime.now(timezone.utc)
    sub = sub_repo.create(
        subscription_id=f"sub_{uuid4().hex[:8]}",
        user_id=user_id,
        plan_id="creator_pro",
        started_at=now,
        current_period_start=now,
        current_period_end=now,
        status="active",
    )
    db.commit()

    # 4. Create user video files and job records
    uploaded_image = uploads_dir / f"{uuid4().hex}.png"
    uploaded_image.write_bytes(b"\x89PNG\r\n\x1a\nFakeImageData")
    generated_video = output_dir / f"{uuid4().hex}.mp4"
    generated_video.write_bytes(b"FakeVideoContent")

    job_repo = VideoJobRepository(db)
    job = job_repo.create(
        job_id=f"job_{uuid4().hex[:8]}",
        user_id=user_id,
        prompt="A sunset over futuristic city",
        provider="mock",
        model="mock-model",
        duration_seconds=5,
        status="completed",
        image_path=str(uploaded_image),
    )
    job.output_path = str(generated_video)
    db.commit()

    # Verify files exist on disk before deletion
    assert uploaded_image.is_file()
    assert generated_video.is_file()

    # 5. Authenticate and call DELETE /api/v1/users/me
    token = create_access_token(user_id)
    delete_res = client.request(
        "DELETE",
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {token}"},
        json={"password": raw_password},
    )
    assert delete_res.status_code == 200, delete_res.text
    body = delete_res.json()
    assert body["status"] == "success"
    assert "permanently deleted" in body["message"].lower()

    # 6. Verify media files are unlinked from disk
    assert not uploaded_image.is_file()
    assert not generated_video.is_file()

    # 7. Verify VideoJobDB record is scrubbed of media and prompt
    db.refresh(job)
    assert job.image_path is None
    assert job.output_path is None
    assert job.prompt == "[Deleted account]"

    # 8. Verify Credit Ledger entries are retained for compliance
    ledger_entries = credit_repo.get_ledger(user_id)
    assert len(ledger_entries) >= 1
    assert ledger_entries[0].id == entry1.id

    # 9. Verify UserCreditAccount balance is zeroed
    account = credit_repo.get_account(user_id)
    assert account.balance_microcredits == 0

    # 10. Verify Subscription is cancelled
    db.refresh(sub)
    assert sub.status == "cancelled"
    assert sub.cancelled_at is not None

    # 11. Verify UserDB is deactivated and anonymized
    db.refresh(user)
    assert user.is_active is False
    assert user.password_hash is None
    assert user.email.startswith(f"deleted_{user_id}@")

    # 12. Verify subsequent requests using the same token fail with 401
    followup_res = client.get(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert followup_res.status_code == 401
    assert "inactive" in followup_res.json()["detail"].lower()


def test_delete_account_password_user_invalid_or_missing_password(client: TestClient, db):
    """
    Verifies that password-authenticated accounts cannot be deleted without supplying
    the valid current password.
    """
    user_repo = UserRepository(db)
    user_id = str(uuid4())
    raw_password = "CorrectPassword123!"
    user = user_repo.create(
        user_id=user_id,
        email=f"pwd-test-{uuid4().hex[:8]}@example.com",
        password_hash=hash_password(raw_password),
        is_active=True,
    )
    db.commit()

    token = create_access_token(user_id)

    # Missing password
    res_missing = client.request(
        "DELETE",
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {token}"},
        json={},
    )
    assert res_missing.status_code == 400
    assert "password is required" in res_missing.json()["detail"].lower()

    # Incorrect password
    res_wrong = client.request(
        "DELETE",
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {token}"},
        json={"password": "WrongPassword999!"},
    )
    assert res_wrong.status_code == 400
    assert "incorrect" in res_wrong.json()["detail"].lower()

    # User remains active
    db.refresh(user)
    assert user.is_active is True


def test_delete_account_oauth_user_success(client: TestClient, db):
    """
    Verifies that OAuth-only accounts (with password_hash=None) require typing
    'DELETE MY ACCOUNT' to confirm deletion and unlinks OAuth records.
    """
    user_repo = UserRepository(db)
    user_id = str(uuid4())
    user = user_repo.create(
        user_id=user_id,
        email=f"oauth-user-{uuid4().hex[:8]}@gmail.com",
        password_hash=None,
        is_active=True,
    )
    db.commit()

    # Link an OAuth provider
    oauth_acc_id = f"oauth_{uuid4().hex[:8]}"
    oauth_acc = UserOAuthAccountDB(
        id=oauth_acc_id,
        user_id=user_id,
        provider="google",
        provider_user_id="google-12345678",
        email=user.email,
    )
    db.add(oauth_acc)
    db.commit()

    token = create_access_token(user_id)

    # Missing confirmation phrase
    res_no_phrase = client.request(
        "DELETE",
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {token}"},
        json={},
    )
    assert res_no_phrase.status_code == 400
    assert "DELETE MY ACCOUNT" in res_no_phrase.json()["detail"]

    # Wrong confirmation phrase
    res_wrong_phrase = client.request(
        "DELETE",
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {token}"},
        json={"confirmation_phrase": "please delete me"},
    )
    assert res_wrong_phrase.status_code == 400

    # Correct confirmation phrase
    res_ok = client.request(
        "DELETE",
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {token}"},
        json={"confirmation_phrase": "DELETE MY ACCOUNT"},
    )
    assert res_ok.status_code == 200

    # User deactivated and OAuth link deleted
    db.refresh(user)
    assert user.is_active is False
    assert user.email.startswith(f"deleted_{user_id}@")

    remaining_oauth = db.get(UserOAuthAccountDB, oauth_acc_id)
    assert remaining_oauth is None


def test_delete_account_blocked_by_active_processing_jobs(client: TestClient, db):
    """
    Verifies that an account cannot be deleted while video generations are actively processing,
    returning HTTP 409 Conflict to protect against race conditions and unbilled charges.
    """
    user_repo = UserRepository(db)
    user_id = str(uuid4())
    raw_password = "MyPassword123!"
    user = user_repo.create(
        user_id=user_id,
        email=f"proc-test-{uuid4().hex[:8]}@example.com",
        password_hash=hash_password(raw_password),
        is_active=True,
    )
    db.commit()

    job_repo = VideoJobRepository(db)
    job = job_repo.create(
        job_id=f"job_proc_{uuid4().hex[:8]}",
        user_id=user_id,
        prompt="Active processing job",
        provider="mock",
        model="mock-model",
        duration_seconds=5,
        status="processing",
    )
    db.commit()

    token = create_access_token(user_id)

    res = client.request(
        "DELETE",
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {token}"},
        json={"password": raw_password},
    )
    assert res.status_code == 409
    assert "actively processing" in res.json()["detail"].lower()

    # User and job remain intact
    db.refresh(user)
    assert user.is_active is True
    db.refresh(job)
    assert job.status == "processing"


def test_delete_account_cancels_queued_jobs_and_refunds(client: TestClient, db, monkeypatch):
    """
    Verifies that if an account has queued jobs during deletion, they are cancelled
    and any charged credits are refunded to the ledger before final deletion.
    """
    monkeypatch.setattr(settings, "WELCOME_CREDITS_MICROCREDITS", 10_000)
    user_repo = UserRepository(db)
    user_id = str(uuid4())
    raw_password = "QueuedPassword123!"
    user = user_repo.create(
        user_id=user_id,
        email=f"queued-test-{uuid4().hex[:8]}@example.com",
        password_hash=hash_password(raw_password),
        is_active=True,
    )
    db.commit()

    # Setup credit account with balance
    credit_service = CreditService(db)
    credit_service.grant_credits(
        user_id=user_id,
        amount_microcredits=10_000,
        entry_type="welcome_bonus",
    )
    db.commit()

    job_id = f"job_queue_{uuid4().hex[:8]}"
    job_repo = VideoJobRepository(db)
    job = job_repo.create(
        job_id=job_id,
        user_id=user_id,
        prompt="Queued video generation",
        provider="mock",
        model="mock-model",
        duration_seconds=5,
        status="queued",
    )
    db.commit()

    # Deduct credits for the queued job
    credit_service.charge_credits(
        user_id=user_id,
        amount_microcredits=2500,
        reference_id=job_id,
    )
    db.commit()

    token = create_access_token(user_id)
    res = client.request(
        "DELETE",
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {token}"},
        json={"password": raw_password},
    )
    assert res.status_code == 200

    # Job is cancelled
    db.refresh(job)
    assert job.status == "cancelled"
    assert "deletion" in job.error.lower()

    # Refund was created in ledger
    refund_entries = [
        e for e in credit_service.repository.get_ledger(user_id)
        if e.entry_type == "refund" and e.reference_id == job_id
    ]
    assert len(refund_entries) == 1
    assert refund_entries[0].amount_microcredits == 2500


def test_delete_account_path_traversal_protection(client: TestClient, db, tmp_path, monkeypatch):
    """
    Verifies that _safe_delete_file strictly enforces paths inside OUTPUT_DIR
    and refuses to unlink files located outside the application output tree.
    """
    output_dir = tmp_path / "app_outputs"
    output_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(settings, "OUTPUT_DIR", str(output_dir))

    # Create a sensitive file outside output_dir
    sensitive_file = tmp_path / "sensitive_outside_file.txt"
    sensitive_file.write_text("critical secret data")

    user_repo = UserRepository(db)
    user_id = str(uuid4())
    raw_password = "Password123!"
    user = user_repo.create(
        user_id=user_id,
        email=f"traversal-{uuid4().hex[:8]}@example.com",
        password_hash=hash_password(raw_password),
        is_active=True,
    )
    db.commit()

    # Craft a job pointing outside output directory
    job_repo = VideoJobRepository(db)
    job = job_repo.create(
        job_id=f"job_trav_{uuid4().hex[:8]}",
        user_id=user_id,
        prompt="Traversal test",
        provider="mock",
        model="mock-model",
        duration_seconds=5,
        status="completed",
        image_path=str(sensitive_file),
    )
    job.output_path = str(sensitive_file)
    db.commit()

    token = create_access_token(user_id)
    res = client.request(
        "DELETE",
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {token}"},
        json={"password": raw_password},
    )
    assert res.status_code == 200

    # Crucial assertion: the sensitive file OUTSIDE output_dir must NOT be deleted!
    assert sensitive_file.is_file()
    assert sensitive_file.read_text() == "critical secret data"


def test_delete_account_post_alias(client: TestClient, db):
    """
    Verifies that POST /api/v1/users/me/delete works as an alias for DELETE /api/v1/users/me.
    """
    user_repo = UserRepository(db)
    user_id = str(uuid4())
    raw_password = "AliasPassword123!"
    user = user_repo.create(
        user_id=user_id,
        email=f"alias-test-{uuid4().hex[:8]}@example.com",
        password_hash=hash_password(raw_password),
        is_active=True,
    )
    db.commit()

    token = create_access_token(user_id)
    res = client.post(
        "/api/v1/users/me/delete",
        headers={"Authorization": f"Bearer {token}"},
        json={"password": raw_password},
    )
    assert res.status_code == 200
    db.refresh(user)
    assert user.is_active is False


def test_delete_account_blocked_with_informative_explanation_when_job_processing(client: TestClient, db):
    """
    Verifies that when a video job is actively processing, account deletion is blocked
    with HTTP 409 and a clear explanation detailing the active job ID, model, and instructions.
    """
    user_repo = UserRepository(db)
    user_id = str(uuid4())
    raw_password = "Password123!"
    user = user_repo.create(
        user_id=user_id,
        email=f"active-explain-{uuid4().hex[:8]}@example.com",
        password_hash=hash_password(raw_password),
        is_active=True,
    )
    db.commit()

    job_repo = VideoJobRepository(db)
    job_id = f"job_active_{uuid4().hex[:8]}"
    now = datetime.now(timezone.utc)
    job = job_repo.create(
        job_id=job_id,
        user_id=user_id,
        prompt="Active running video",
        provider="custom_ai",
        model="custom-v1",
        duration_seconds=5,
        status="processing",
    )
    job.started_at = now
    db.commit()

    token = create_access_token(user_id)
    res = client.request(
        "DELETE",
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {token}"},
        json={"password": raw_password},
    )
    assert res.status_code == 409
    detail = res.json()["detail"]
    assert job_id in detail
    assert "custom-v1" in detail
    assert "custom_ai" in detail
    assert "actively processing" in detail.lower()
    assert "wait for active generations to complete" in detail.lower()

    # User remains active and job is still processing
    db.refresh(user)
    assert user.is_active is True
    db.refresh(job)
    assert job.status == "processing"


def test_delete_account_failed_provider_cancellation_preserves_job_and_blocks_deletion(
    client: TestClient, db, monkeypatch
):
    """
    Verifies that if provider cancellation fails, the job is NOT marked failed or cancelled locally,
    credits are NOT refunded prematurely, and account deletion is blocked to prevent orphan provider jobs.
    """
    from backend.providers.fal import FalVideoProvider

    def mock_failing_cancel(*, model_id: str, request_id: str):
        raise RuntimeError("fal.ai API network failure")

    monkeypatch.setattr(FalVideoProvider, "cancel_request", mock_failing_cancel)

    user_repo = UserRepository(db)
    user_id = str(uuid4())
    raw_password = "Password123!"
    user = user_repo.create(
        user_id=user_id,
        email=f"fail-cancel-{uuid4().hex[:8]}@example.com",
        password_hash=hash_password(raw_password),
        is_active=True,
    )
    db.commit()

    credit_repo = CreditRepository(db)
    credit_service = CreditService(db)
    credit_repo.create_account(user_id)
    credit_repo.add_credits(
        user_id=user_id,
        amount_microcredits=5000,
        entry_type="purchase",
        reference_id="ref_purchase",
    )
    db.commit()

    job_repo = VideoJobRepository(db)
    job_id = f"job_fal_{uuid4().hex[:8]}"
    job = job_repo.create(
        job_id=job_id,
        user_id=user_id,
        prompt="Running fal video",
        provider="fal",
        model="fal-ai/fast-svd",
        duration_seconds=5,
        status="processing",
    )
    job.provider_request_id = "fal-request-abc-123"
    job.started_at = datetime.now(timezone.utc)
    db.commit()

    # Charge credits for this job
    credit_repo.deduct_credits(
        user_id=user_id,
        amount_microcredits=2500,
        entry_type="generation",
        reference_id=job_id,
    )
    db.commit()

    token = create_access_token(user_id)
    res = client.request(
        "DELETE",
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {token}"},
        json={"password": raw_password},
    )

    assert res.status_code == 409
    detail = res.json()["detail"]
    assert "Provider cancellation failed" in detail
    assert job_id in detail

    # Job is NOT cancelled or failed locally - remains processing!
    db.refresh(job)
    assert job.status == "processing"
    assert job.provider_request_id == "fal-request-abc-123"

    # User remains active and no duplicate/premature refund occurred
    db.refresh(user)
    assert user.is_active is True
    refund_entries = [
        e for e in credit_service.repository.get_ledger(user_id)
        if e.entry_type == "refund" and e.reference_id == job_id
    ]
    assert len(refund_entries) == 0


def test_delete_account_successful_provider_cancellation_unblocks_deletion(
    client: TestClient, db, monkeypatch
):
    """
    Verifies that if provider cancellation succeeds, the job is safely cancelled and refunded,
    allowing account deletion to proceed without blocking.
    """
    from backend.providers.fal import FalVideoProvider

    cancelled_calls = []

    def mock_successful_cancel(*, model_id: str, request_id: str):
        cancelled_calls.append((model_id, request_id))

    monkeypatch.setattr(FalVideoProvider, "cancel_request", mock_successful_cancel)

    user_repo = UserRepository(db)
    user_id = str(uuid4())
    raw_password = "Password123!"
    user = user_repo.create(
        user_id=user_id,
        email=f"succ-cancel-{uuid4().hex[:8]}@example.com",
        password_hash=hash_password(raw_password),
        is_active=True,
    )
    db.commit()

    credit_repo = CreditRepository(db)
    credit_service = CreditService(db)
    credit_repo.create_account(user_id)
    credit_repo.add_credits(
        user_id=user_id,
        amount_microcredits=5000,
        entry_type="purchase",
        reference_id="ref_purchase_succ",
    )
    db.commit()

    job_repo = VideoJobRepository(db)
    job_id = f"job_fal_succ_{uuid4().hex[:8]}"
    job = job_repo.create(
        job_id=job_id,
        user_id=user_id,
        prompt="Running fal video to cancel",
        provider="fal",
        model="fal-ai/fast-svd",
        duration_seconds=5,
        status="processing",
    )
    job.provider_request_id = "fal-request-succ-999"
    job.started_at = datetime.now(timezone.utc)
    db.commit()

    credit_repo.deduct_credits(
        user_id=user_id,
        amount_microcredits=2500,
        entry_type="generation",
        reference_id=job_id,
    )
    db.commit()

    token = create_access_token(user_id)
    res = client.request(
        "DELETE",
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {token}"},
        json={"password": raw_password},
    )

    assert res.status_code == 200
    assert len(cancelled_calls) == 1
    assert cancelled_calls[0] == ("fal-ai/fast-svd", "fal-request-succ-999")

    # Job is cancelled and refund entry was created
    db.refresh(job)
    assert job.status == "cancelled"
    refund_entries = [
        e for e in credit_service.repository.get_ledger(user_id)
        if e.entry_type == "refund" and e.reference_id == job_id
    ]
    assert len(refund_entries) == 1

    # User is deactivated
    db.refresh(user)
    assert user.is_active is False


def test_delete_account_retry_after_job_reaches_terminal_status(client: TestClient, db):
    """
    Verifies that a user whose deletion was initially blocked by a processing job
    can successfully delete their account once the job reaches a terminal status (completed).
    """
    user_repo = UserRepository(db)
    user_id = str(uuid4())
    raw_password = "Password123!"
    user = user_repo.create(
        user_id=user_id,
        email=f"retry-terminal-{uuid4().hex[:8]}@example.com",
        password_hash=hash_password(raw_password),
        is_active=True,
    )
    db.commit()

    job_repo = VideoJobRepository(db)
    job_id = f"job_retry_{uuid4().hex[:8]}"
    job = job_repo.create(
        job_id=job_id,
        user_id=user_id,
        prompt="Job waiting to complete",
        provider="mock",
        model="mock-v1",
        duration_seconds=5,
        status="processing",
    )
    job.started_at = datetime.now(timezone.utc)
    db.commit()

    token = create_access_token(user_id)

    # 1. First attempt is blocked with 409
    res1 = client.request(
        "DELETE",
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {token}"},
        json={"password": raw_password},
    )
    assert res1.status_code == 409

    # 2. Job reaches terminal status (e.g. completed)
    job.status = "completed"
    job.completed_at = datetime.now(timezone.utc)
    db.commit()

    # 3. Retry account deletion succeeds
    res2 = client.request(
        "DELETE",
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {token}"},
        json={"password": raw_password},
    )
    assert res2.status_code == 200
    db.refresh(user)
    assert user.is_active is False


def test_delete_account_stale_job_without_provider_request_safe_recovery(client: TestClient, db):
    """
    Verifies that orphaned jobs with no provider_request_id that exceeded the timeout threshold
    are safely failed and refunded (since no provider was ever contacted), allowing deletion to succeed.
    """
    user_repo = UserRepository(db)
    user_id = str(uuid4())
    raw_password = "Password123!"
    user = user_repo.create(
        user_id=user_id,
        email=f"stale-recover-{uuid4().hex[:8]}@example.com",
        password_hash=hash_password(raw_password),
        is_active=True,
    )
    db.commit()

    credit_repo = CreditRepository(db)
    credit_service = CreditService(db)
    credit_repo.create_account(user_id)
    credit_repo.add_credits(
        user_id=user_id,
        amount_microcredits=5000,
        entry_type="purchase",
        reference_id="ref_purchase_stale",
    )
    db.commit()

    job_repo = VideoJobRepository(db)
    job_id = f"job_stale_{uuid4().hex[:8]}"
    # Job was started 2 hours ago (well beyond 900s timeout) and never got a provider_request_id
    past_time = datetime.now(timezone.utc) - timedelta(hours=2)
    job = job_repo.create(
        job_id=job_id,
        user_id=user_id,
        prompt="Crashed worker job",
        provider="fal",
        model="fal-ai/fast-svd",
        duration_seconds=5,
        status="processing",
    )
    job.started_at = past_time
    job.created_at = past_time
    job.provider_request_id = None
    db.commit()

    credit_repo.deduct_credits(
        user_id=user_id,
        amount_microcredits=2500,
        entry_type="generation",
        reference_id=job_id,
    )
    db.commit()

    token = create_access_token(user_id)
    res = client.request(
        "DELETE",
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {token}"},
        json={"password": raw_password},
    )

    assert res.status_code == 200
    db.refresh(job)
    assert job.status == "failed"
    assert "timed out" in job.error.lower()

    # Refund ledger entry was created
    refund_entries = [
        e for e in credit_service.repository.get_ledger(user_id)
        if e.entry_type == "refund" and e.reference_id == job_id
    ]
    assert len(refund_entries) == 1
    assert refund_entries[0].amount_microcredits == 2500

    # User is deactivated
    db.refresh(user)
    assert user.is_active is False


def test_repeated_deletion_requests_idempotent_no_duplicate_refunds(client: TestClient, db):
    """
    Verifies that calling refund_failed_generation repeatedly for the same job is strictly idempotent
    and that repeated deletion requests do not corrupt the credit ledger or generate duplicate refunds.
    """
    user_repo = UserRepository(db)
    user_id = str(uuid4())
    raw_password = "Password123!"
    user = user_repo.create(
        user_id=user_id,
        email=f"idempotent-del-{uuid4().hex[:8]}@example.com",
        password_hash=hash_password(raw_password),
        is_active=True,
    )
    db.commit()

    credit_repo = CreditRepository(db)
    credit_service = CreditService(db)
    credit_repo.create_account(user_id)
    credit_repo.add_credits(
        user_id=user_id,
        amount_microcredits=10000,
        entry_type="purchase",
        reference_id="ref_idempotent_initial",
    )
    db.commit()

    job_repo = VideoJobRepository(db)
    job_id = f"job_idem_{uuid4().hex[:8]}"
    job = job_repo.create(
        job_id=job_id,
        user_id=user_id,
        prompt="Queued job to delete",
        provider="fal",
        model="fal-ai/fast-svd",
        duration_seconds=5,
        status="queued",
    )
    db.commit()

    credit_repo.deduct_credits(
        user_id=user_id,
        amount_microcredits=3000,
        entry_type="generation",
        reference_id=job_id,
    )
    db.commit()

    token = create_access_token(user_id)

    # 1. Execute account deletion
    res = client.request(
        "DELETE",
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {token}"},
        json={"password": raw_password},
    )
    assert res.status_code == 200

    # 2. Verify exactly one refund ledger entry was created
    refunds = [
        e for e in credit_service.repository.get_ledger(user_id)
        if e.entry_type == "refund" and e.reference_id == job_id
    ]
    assert len(refunds) == 1
    assert refunds[0].amount_microcredits == 3000

    # 3. Simulate another explicit call to refund_failed_generation for the same job
    duplicate_attempt = credit_repo.refund_failed_generation(job_id=job_id)
    assert duplicate_attempt.id == refunds[0].id

    # Count of refund entries in the ledger remains exactly 1!
    refunds_after = [
        e for e in credit_service.repository.get_ledger(user_id)
        if e.entry_type == "refund" and e.reference_id == job_id
    ]
    assert len(refunds_after) == 1

    # 4. Subsequent deletion requests with the same token are rejected (401) because user was deactivated
    res2 = client.request(
        "DELETE",
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {token}"},
        json={"password": raw_password},
    )
    assert res2.status_code == 401
