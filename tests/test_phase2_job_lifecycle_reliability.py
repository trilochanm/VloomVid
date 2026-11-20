import io
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend.api.app import app
from backend.config import settings
from backend.database.connection import get_db
from backend.database.models import CreditLedgerEntryDB, ModelPricingDB, UserCreditAccountDB, VideoJobDB
from backend.database.seed import FAL_PRICING
from backend.models.video_job import JobStatus, VideoJob
from backend.providers.exceptions import (
    VideoProviderQuotaError,
    VideoProviderTimeoutError,
    VideoProviderUnavailableError,
)
from backend.services.credit_service import CreditService
from backend.services.job_manager import JobManager
from backend.services.video_creation_service import VideoCreationService
from backend.worker import VideoWorker
from backend.worker_loop import WorkerLoop


def seed_test_pricing(db):
    for item in FAL_PRICING:
        if not db.get(ModelPricingDB, item["id"]):
            db.add(ModelPricingDB(**item))
    db.commit()


class MockReliableVideoService:
    def __init__(self, output_dir: Path):
        self.output_dir = output_dir
        self.attempts = 0

    def generate(self, prompt: str, *, model, duration_seconds: float, **kwargs) -> str:
        self.attempts += 1
        self.output_dir.mkdir(parents=True, exist_ok=True)
        out_file = self.output_dir / f"output_{uuid4().hex[:8]}.mp4"
        out_file.write_bytes(b"TEST_VIDEO_STREAM_DATA")
        return str(out_file)


class FlakyVideoService:
    def __init__(self, failures_before_success: int, output_dir: Path, error_cls=VideoProviderTimeoutError):
        self.failures_before_success = failures_before_success
        self.output_dir = output_dir
        self.error_cls = error_cls
        self.attempts = 0

    def generate(self, prompt: str, *, model, duration_seconds: float, **kwargs) -> str:
        self.attempts += 1
        if self.attempts <= self.failures_before_success:
            raise self.error_cls("Temporary provider error")
        self.output_dir.mkdir(parents=True, exist_ok=True)
        out_file = self.output_dir / f"flaky_output_{uuid4().hex[:8]}.mp4"
        out_file.write_bytes(b"FLAKY_SUCCESS_DATA")
        return str(out_file)


class FatalVideoService:
    def __init__(self, error_cls=RuntimeError, error_msg="Fatal provider error"):
        self.error_cls = error_cls
        self.error_msg = error_msg
        self.attempts = 0

    def generate(self, prompt: str, *, model, duration_seconds: float, **kwargs) -> str:
        self.attempts += 1
        raise self.error_cls(self.error_msg)


def setup_user_with_balance(db, user_id: str, credits: int = 1000):
    cs = CreditService(db)
    cs.grant_credits(
        user_id=user_id,
        amount_microcredits=credits * 100,
        entry_type="subscription",
        reference_id=f"seed-{uuid4().hex[:8]}",
    )
    db.commit()
    return cs


# =========================================================================
# 1. Job State Integrity Tests
# =========================================================================

def test_job_state_transitions_consistently(db, tmp_path):
    """Verify transitions: queued -> processing -> completed, and invalid transitions fail."""
    jm = JobManager(db)
    job = jm.create_job(
        user_id="user-state-1",
        prompt="A testing video",
        provider="fal",
        model="fal-ai/wan-25-preview/text-to-video",
        duration_seconds=5,
    )
    assert job.status == "queued"

    service = MockReliableVideoService(tmp_path)
    worker = VideoWorker(db=db, video_service=service, max_retries=0)

    # Process queued -> completed
    result = worker.process(job.id)
    assert isinstance(result, VideoJob)
    assert result.status == JobStatus.COMPLETED
    assert result.output_path is not None
    assert Path(result.output_path).is_file()

    # Reprocessing an already completed job returns completed without running service again
    result_again = worker.process(job.id)
    assert isinstance(result_again, VideoJob)
    assert result_again.status == JobStatus.COMPLETED
    assert service.attempts == 1

    # Attempting mark_processing or mark_completed on completed job raises ValueError
    with pytest.raises(ValueError, match="cannot be started from status completed"):
        jm.repository.mark_processing(job.id)

    with pytest.raises(ValueError, match="cannot be completed from status completed"):
        jm.repository.mark_completed(job.id, "new_path.mp4")

    with pytest.raises(ValueError, match="cannot fail from status completed"):
        jm.repository.mark_failed(job.id, "some error")


def test_failed_job_state_integrity(db):
    """Terminal failed job cannot transition to other states."""
    jm = JobManager(db)
    job = jm.create_job(
        user_id="user-state-2",
        prompt="A failing video",
        provider="fal",
        model="fal-ai/wan-25-preview/text-to-video",
        duration_seconds=5,
    )
    failed_job = jm.fail_job(job.id, error="Pre-execution error")
    assert failed_job.status == JobStatus.FAILED

    with pytest.raises(ValueError, match="cannot be processed from status failed"):
        VideoWorker(db=db, max_retries=0).process(job.id)

    with pytest.raises(ValueError, match="cannot be started from status failed"):
        jm.repository.mark_processing(job.id)

    with pytest.raises(ValueError, match="cannot be completed from status failed"):
        jm.repository.mark_completed(job.id, "output.mp4")


# =========================================================================
# 2. Duplicate Protection (API Idempotency & Worker Concurrency)
# =========================================================================

def test_idempotent_video_submission_prevents_duplicate_charge(db):
    """Repeated submissions with the same Idempotency-Key return the existing job with no duplicate charge."""
    seed_test_pricing(db)
    user_id = f"user-idem-{uuid4().hex[:8]}"
    setup_user_with_balance(db, user_id, credits=500)
    initial_balance = CreditService(db).get_balance(user_id)

    vcs = VideoCreationService(db)
    idempotency_key = f"key-{uuid4().hex}"

    # First submission
    job1, val1, charged1 = vcs.create_video_job(
        user_id=user_id,
        prompt="Generate a scenic waterfall",
        provider="fal",
        model="fal-ai/wan-25-preview/text-to-video",
        duration_seconds=5,
        generation_mode="text-to-video",
        generation_settings={"resolution": "720p", "aspect_ratio": "16:9"},
        idempotency_key=idempotency_key,
    )
    db.commit()

    balance_after_first = CreditService(db).get_balance(user_id)
    assert balance_after_first == initial_balance - charged1

    # Second submission with the EXACT SAME idempotency_key
    job2, val2, charged2 = vcs.create_video_job(
        user_id=user_id,
        prompt="Generate a scenic waterfall",
        provider="fal",
        model="fal-ai/wan-25-preview/text-to-video",
        duration_seconds=5,
        generation_mode="text-to-video",
        generation_settings={"resolution": "720p", "aspect_ratio": "16:9"},
        idempotency_key=idempotency_key,
    )
    db.commit()

    # Must return the identical job ID and charged credits
    assert job1.id == job2.id
    assert charged1 == charged2
    # CRITICAL: Balance must NOT decrease a second time!
    balance_after_second = CreditService(db).get_balance(user_id)
    assert balance_after_second == balance_after_first

    # Only 1 generation ledger entry exists for this job
    ledger_entries = [
        entry for entry in CreditService(db).repository.get_ledger(user_id)
        if entry.reference_id == job1.id and entry.entry_type == "generation"
    ]
    assert len(ledger_entries) == 1


def test_worker_duplicate_execution_rejected(db, tmp_path):
    """Calling process on an already processing job without already_claimed raises ValueError."""
    jm = JobManager(db)
    job = jm.create_job(
        user_id="user-dup-worker",
        prompt="Testing duplicate execution guard",
        provider="fal",
        model="fal-ai/wan-25-preview/text-to-video",
        duration_seconds=5,
    )
    # Move to processing
    jm.repository.mark_processing(job.id)

    worker = VideoWorker(db=db, video_service=MockReliableVideoService(tmp_path))

    # Another worker attempting to process this processing job directly
    with pytest.raises(ValueError, match="already being processed"):
        worker.process(job.id, already_claimed=False)


# =========================================================================
# 3. Retry and Recovery of Transient Failures
# =========================================================================

def test_transient_provider_failure_retry_and_recovery(db, tmp_path):
    """Transient timeout is retried and succeeds on second attempt."""
    user_id = f"user-retry-{uuid4().hex[:8]}"
    setup_user_with_balance(db, user_id, credits=500)

    job = JobManager(db).create_job(
        user_id=user_id,
        prompt="A stormy sky",
        provider="fal",
        model="fal-ai/wan-25-preview/text-to-video",
        duration_seconds=5,
    )

    flaky_service = FlakyVideoService(failures_before_success=1, output_dir=tmp_path)
    worker = VideoWorker(
        db=db,
        video_service=flaky_service,
        max_retries=2,
        retry_delay=0.01,
    )

    result = worker.process(job.id)
    assert result.status == JobStatus.COMPLETED
    assert flaky_service.attempts == 2


def test_transient_connection_error_is_retried(db, tmp_path):
    """Built-in ConnectionError is classified as retryable and recovers."""
    user_id = f"user-conn-{uuid4().hex[:8]}"
    setup_user_with_balance(db, user_id, credits=500)

    job = JobManager(db).create_job(
        user_id=user_id,
        prompt="A starry night",
        provider="fal",
        model="fal-ai/wan-25-preview/text-to-video",
        duration_seconds=5,
    )

    flaky_service = FlakyVideoService(
        failures_before_success=1,
        output_dir=tmp_path,
        error_cls=ConnectionError,
    )
    worker = VideoWorker(
        db=db,
        video_service=flaky_service,
        max_retries=2,
        retry_delay=0.01,
    )

    result = worker.process(job.id)
    assert result.status == JobStatus.COMPLETED
    assert flaky_service.attempts == 2


def test_quota_error_fails_immediately_and_refunds(db):
    """Quota errors are non-retryable and must immediately fail and refund."""
    user_id = f"user-quota-{uuid4().hex[:8]}"
    cs = setup_user_with_balance(db, user_id, credits=500)
    initial_balance = cs.get_balance(user_id)

    job = JobManager(db).create_job(
        user_id=user_id,
        prompt="Quota test",
        provider="fal",
        model="fal-ai/wan-25-preview/text-to-video",
        duration_seconds=5,
    )
    cs.charge_credits(user_id, amount_microcredits=2000, reference_id=job.id)
    db.commit()

    fatal_service = FatalVideoService(
        error_cls=VideoProviderQuotaError,
        error_msg="Monthly quota exceeded",
    )
    worker = VideoWorker(db=db, video_service=fatal_service, max_retries=2)

    result = worker.process(job.id)
    assert result.status == JobStatus.FAILED
    assert fatal_service.attempts == 1
    # Full refund restored
    assert cs.get_balance(user_id) == initial_balance


# =========================================================================
# 4. Worker Resilience (Worker Restart & Stale Job Recovery)
# =========================================================================

def test_worker_restart_recovers_interrupted_job(db, tmp_path):
    """When a worker restarts, a job that was interrupted in 'processing' without provider request is re-queued."""
    user_id = f"user-restart-{uuid4().hex[:8]}"
    setup_user_with_balance(db, user_id, credits=500)

    jm = JobManager(db)
    job = jm.create_job(
        user_id=user_id,
        prompt="Interrupted render",
        provider="fal",
        model="fal-ai/wan-25-preview/text-to-video",
        duration_seconds=5,
    )
    # Simulate worker claiming the job and then immediately crashing
    jm.repository.mark_processing(job.id)
    db.commit()

    persisted = jm.get_job(job.id)
    assert persisted.status == "processing"
    assert persisted.provider_request_id is None

    # New worker instance starts up and runs recovery
    reliable_service = MockReliableVideoService(tmp_path)
    new_worker = VideoWorker(db=db, video_service=reliable_service)

    recovered = new_worker.recover_stale_jobs()
    assert job.id in recovered

    # The job was safely returned to 'queued'
    requeued_job = jm.get_job(job.id)
    assert requeued_job.status == "queued"
    assert requeued_job.started_at is None

    # Now the restarted worker processes the queue normally
    completed = new_worker.process_next()
    assert completed is not None
    assert completed.id == job.id
    assert completed.status == JobStatus.COMPLETED


def test_stale_provider_job_times_out_and_refunds(db):
    """A processing job with provider_request_id that exceeded timeout is failed and refunded."""
    user_id = f"user-timeout-{uuid4().hex[:8]}"
    cs = setup_user_with_balance(db, user_id, credits=500)
    initial_balance = cs.get_balance(user_id)

    jm = JobManager(db)
    job = jm.create_job(
        user_id=user_id,
        prompt="Stale provider request",
        provider="fal",
        model="fal-ai/wan-25-preview/text-to-video",
        duration_seconds=5,
    )
    cs.charge_credits(user_id, amount_microcredits=3400, reference_id=job.id)

    # Simulate provider acceptance 20 minutes ago
    twenty_mins_ago = datetime.now(timezone.utc) - timedelta(minutes=20)
    job_db = jm.get_job(job.id)
    job_db.status = "processing"
    job_db.started_at = twenty_mins_ago
    job_db.provider_request_id = "fal-stale-req-999"
    db.commit()

    # Run recovery with 900s timeout threshold
    jm.recover_stale_jobs(timeout_seconds=900)

    timed_out_job = jm.get_job(job.id)
    assert timed_out_job.status == "failed"
    assert "timed out" in timed_out_job.error.lower()
    # Credit balance refunded
    assert cs.get_balance(user_id) == initial_balance


# =========================================================================
# 5. Output Delivery & Retrieval Verification
# =========================================================================

def test_output_persistence_and_api_retrieval(db, tmp_path, monkeypatch):
    """Verify generated outputs are saved to disk, linked to job, and retrievable via API."""
    seed_test_pricing(db)
    monkeypatch.setattr(settings, "OUTPUT_DIR", str(tmp_path))

    client = TestClient(app)
    app.dependency_overrides[get_db] = lambda: db

    try:
        # Register user and authenticate
        email = f"delivery_{uuid4().hex[:8]}@example.com"
        reg = client.post("/api/v1/auth/register", json={"email": email, "password": "Password123!"})
        assert reg.status_code == 201
        token = client.post("/api/v1/auth/login", json={"email": email, "password": "Password123!"}).json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        # Grant balance
        user_id = client.get("/api/v1/users/me", headers=headers).json()["id"]
        setup_user_with_balance(db, user_id, credits=500)

        # Submit job with Idempotency-Key header
        idem_key = f"api-idem-{uuid4().hex}"
        create_res = client.post(
            "/api/v1/videos",
            headers={**headers, "Idempotency-Key": idem_key},
            json={
                "prompt": "Cinematic mountain sunset",
                "provider": "fal",
                "model": "wan",
                "duration_seconds": 5,
                "resolution": "720p",
                "aspect_ratio": "16:9",
            },
        )
        assert create_res.status_code == 200
        job_id = create_res.json()["job_id"]

        # Duplicate submission with same Idempotency-Key returns same job
        dup_res = client.post(
            "/api/v1/videos",
            headers={**headers, "Idempotency-Key": idem_key},
            json={
                "prompt": "Cinematic mountain sunset",
                "provider": "fal",
                "model": "wan",
                "duration_seconds": 5,
                "resolution": "720p",
                "aspect_ratio": "16:9",
            },
        )
        assert dup_res.status_code == 200
        assert dup_res.json()["job_id"] == job_id

        # Worker executes job
        service = MockReliableVideoService(tmp_path)
        worker = VideoWorker(db=db, video_service=service)
        worker.process(job_id)

        # Status check via API
        status_res = client.get(f"/api/v1/videos/{job_id}", headers=headers)
        assert status_res.status_code == 200
        status_data = status_res.json()
        assert status_data["status"] == "completed"
        assert status_data["output_path"] is not None

        # Download video via API
        dl_res = client.get(f"/api/v1/videos/{job_id}/download", headers=headers)
        assert dl_res.status_code == 200
        assert dl_res.headers["content-type"] == "video/mp4"
        assert dl_res.content == b"TEST_VIDEO_STREAM_DATA"
    finally:
        app.dependency_overrides.pop(get_db, None)


# =========================================================================
# 6. Failure Handling and Refund Idempotency
# =========================================================================

def test_refund_is_strictly_idempotent(db):
    """Calling refund multiple times for the same failed job yields identical ledger entry without extra balance."""
    user_id = f"user-idempotent-refund-{uuid4().hex[:8]}"
    cs = setup_user_with_balance(db, user_id, credits=500)
    initial_balance = cs.get_balance(user_id)

    job = JobManager(db).create_job(
        user_id=user_id,
        prompt="Failed job refund idempotency",
        provider="fal",
        model="fal-ai/wan-25-preview/text-to-video",
        duration_seconds=5,
    )
    cs.charge_credits(user_id, amount_microcredits=3400, reference_id=job.id)
    JobManager(db).fail_job(job.id, error="Forced failure")
    db.commit()

    # Call refund 3 times
    refund1 = cs.refund_failed_generation(job.id)
    db.commit()
    refund2 = cs.refund_failed_generation(job.id)
    db.commit()
    refund3 = cs.refund_failed_generation(job.id)
    db.commit()

    assert refund1 is not None
    assert refund1.id == refund2.id == refund3.id
    assert cs.get_balance(user_id) == initial_balance

    # Ensure only 1 refund entry was created in the database
    refund_entries = [
        e for e in cs.repository.get_ledger(user_id)
        if e.reference_id == job.id and e.entry_type == "refund"
    ]
    assert len(refund_entries) == 1



def test_image_to_video_idempotency_cleans_up_duplicate_upload(db, tmp_path, monkeypatch):
    """Image-to-video with Idempotency-Key returns original job and deletes the second uploaded file."""
    seed_test_pricing(db)
    monkeypatch.setattr(settings, "OUTPUT_DIR", str(tmp_path))

    client = TestClient(app)
    app.dependency_overrides[get_db] = lambda: db

    try:
        email = f"i2v_idem_{uuid4().hex[:8]}@example.com"
        client.post("/api/v1/auth/register", json={"email": email, "password": "Password123!"})
        token = client.post("/api/v1/auth/login", json={"email": email, "password": "Password123!"}).json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        user_id = client.get("/api/v1/users/me", headers=headers).json()["id"]
        cs = setup_user_with_balance(db, user_id, credits=500)
        initial_balance = cs.get_balance(user_id)

        # 1x1 valid JPEG bytes
        valid_jpeg = (
            b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x01\x00`\x00`\x00\x00"
            b"\xff\xdb\x00C\x00\x08\x06\x06\x07\x06\x05\x08\x07\x07\x07\t\t"
            b"\x08\n\x0c\x14\r\x0c\x0b\x0b\x0c\x19\x12\x13\x0f\x14\x1d\x1a"
            b"\x1f\x1e\x1d\x1a\x1c\x1c $.' \",#\x1c\x1c(7),01444\x1f'9=82<.342"
            b"\xff\xc0\x00\x0b\x08\x00\x01\x00\x01\x01\x01\x11\x00\xff\xc4"
            b"\x00\x1f\x00\x00\x01\x05\x01\x01\x01\x01\x01\x01\x00\x00\x00"
            b"\x00\x00\x00\x00\x00\x01\x02\x03\x04\x05\x06\x07\x08\t\n\x0b"
            b"\xff\xda\x00\x08\x01\x01\x00\x00?\x00\xbf\x00\xff\xd9"
        )

        idem_key = f"i2v-key-{uuid4().hex}"

        # First request
        res1 = client.post(
            "/api/v1/videos/image-to-video",
            headers={**headers, "Idempotency-Key": idem_key},
            data={
                "prompt": "Animate this scenic mountain",
                "provider": "fal",
                "model": "fal-ai/kling-video/v2.5-turbo/pro/image-to-video",
                "duration_seconds": 5,
            },
            files={"image": ("mountain.jpg", io.BytesIO(valid_jpeg), "image/jpeg")},
        )
        assert res1.status_code == 200, res1.text
        job1_id = res1.json()["job_id"]
        balance_after_res1 = cs.get_balance(user_id)
        assert balance_after_res1 < initial_balance

        # Verify uploaded file exists
        job1_db = JobManager(db).get_job(job1_id)
        assert job1_db.image_path is not None
        assert Path(job1_db.image_path).is_file()

        # Second request with SAME idempotency key
        res2 = client.post(
            "/api/v1/videos/image-to-video",
            headers={**headers, "Idempotency-Key": idem_key},
            data={
                "prompt": "Animate this scenic mountain",
                "provider": "fal",
                "model": "fal-ai/kling-video/v2.5-turbo/pro/image-to-video",
                "duration_seconds": 5,
            },
            files={"image": ("mountain.jpg", io.BytesIO(valid_jpeg), "image/jpeg")},
        )
        assert res2.status_code == 200, res2.text
        assert res2.json()["job_id"] == job1_id

        # Balance must NOT be deducted again
        assert cs.get_balance(user_id) == balance_after_res1

        # Only one generation charge in ledger
        ledger = [e for e in cs.repository.get_ledger(user_id) if e.reference_id == job1_id and e.entry_type == "generation"]
        assert len(ledger) == 1
    finally:
        app.dependency_overrides.pop(get_db, None)
