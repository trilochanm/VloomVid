import subprocess
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient

from backend.api.app import app
from backend.auth.dependencies import get_current_user
from backend.database.connection import get_db
from backend.config import settings
from backend.database.models import (
    CreditLedgerEntryDB,
    ModelPricingDB,
    UserCreditAccountDB,
    UserDB,
    VideoJobDB,
)
from backend.services.credit_service import CreditService
from backend.providers.fal import FalVideoProvider
from backend.providers.huggingface import HuggingFaceVideoProvider
from backend.services.video_service import VideoService
from backend.worker import VideoWorker


WAN_MODEL = "fal-ai/wan-25-preview/text-to-video"
PRODUCTION_FAL_JOB_IDS = {
    "97a006a9-cbe7-4a69-98ef-c602905449f7",
    "81a73e8a-cec7-47d6-a30f-5a4fbaa6ab19",
}


def test_authenticated_api_to_worker_e2e(db, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "FAL_KEY", "")
    monkeypatch.setattr(settings, "VIDEO_PROVIDER", "mock")
    monkeypatch.setattr(settings, "OUTPUT_DIR", str(tmp_path))
    # Create an isolated test user in the fixture database.
    user = UserDB(
        id=f"e2e-user-{uuid4().hex}",
        email=f"e2e-{uuid4().hex}@example.com",
        password_hash="not-used-by-this-test",
    )
    db.add(
        ModelPricingDB(
            id="e2e_fal_wan_25",
            provider="fal",
            model="fal-ai/wan-25-preview/text-to-video",
            input_type="text",
            output_type="video",
            billing_unit="second",
            billing_quantity=1,
            price_usd_micros=50000,
            pricing_parameters={
                "rates": {
                    "480p": 50000,
                    "720p": 100000,
                    "1080p": 150000,
                },
            },
            is_active=True,
        )
    )



    db.flush()

    CreditService(db).grant_credits(
        user_id=user.id,
        amount_microcredits=20000,
        entry_type="subscription",
        reference_id=f"e2e-credits-{uuid4().hex}",
        description="E2E test credits",
    )
    db.commit()

    # Override dependencies so the API uses the test database
    # and the test user, without requiring a real JWT.
    def override_get_db():
        yield db

    def override_current_user():
        return user

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = override_current_user

    try:
        assert all(db.get(VideoJobDB, job_id) is None
                   for job_id in PRODUCTION_FAL_JOB_IDS)

        def local_ffmpeg(command, **kwargs):
            Path(command[-1]).write_bytes(b"MOCK E2E VIDEO OUTPUT")
            return subprocess.CompletedProcess(command, 0, "", "")

        def fail_if_external_provider_called(*args, **kwargs):
            raise AssertionError("An external inference provider was invoked.")

        monkeypatch.setattr(
            "backend.providers.mock.subprocess.run",
            local_ffmpeg,
        )
        monkeypatch.setattr(
            FalVideoProvider, "generate", fail_if_external_provider_called
        )
        monkeypatch.setattr(
            HuggingFaceVideoProvider,
            "generate",
            fail_if_external_provider_called,
        )

        with TestClient(app) as client:
            response = client.post(
                "/api/v1/videos",
                json={
                    "prompt": "Create a cinematic coffee advertisement.",
                    "provider": "fal",
                    "model": WAN_MODEL,
                    "duration_seconds": 5,
                    "resolution": "720p",
                    "aspect_ratio": "16:9",
                },
            )

            assert response.status_code in (200, 201), response.text
            created = response.json()
            job_id = created["job_id"]

            assert created["status"] == "queued"
            assert created["charged_credits"] == 100

            worker = VideoWorker(db=db, max_retries=0, retry_delay=0)

            result = worker.process_next()

            assert result is not None
            assert result.id == job_id
            assert result.status.value == "completed"
            assert result.output_path is not None
            assert Path(result.output_path).read_bytes() == b"MOCK E2E VIDEO OUTPUT"
            assert all(db.get(VideoJobDB, production_id) is None
                       for production_id in PRODUCTION_FAL_JOB_IDS)

            status_response = client.get(
                f"/api/v1/videos/{job_id}"
            )
            assert status_response.status_code == 200

            final_status = status_response.json()
            assert final_status["job_id"] == job_id
            assert final_status["status"] == "completed"
            assert final_status["output_path"] is not None
            assert final_status["started_at"] is not None
            assert final_status["completed_at"] is not None
            assert "estimated_cost_usd" not in final_status
            assert "actual_cost_usd" not in final_status
            assert "cost_status" not in final_status
            assert "customer_value_usd" not in final_status
            assert "provider_usage_quantity" not in final_status
            assert "provider_usage_unit" not in final_status
            assert db.get(VideoJobDB, job_id).estimated_cost_usd_micros == 500_000

            download_response = client.get(
                f"/api/v1/videos/{job_id}/download"
            )
            assert download_response.status_code == 200
            assert download_response.content == b"MOCK E2E VIDEO OUTPUT"

            ledger_entries = (
                db.query(CreditLedgerEntryDB)
                .filter(
                    CreditLedgerEntryDB.user_id == user.id,
                    CreditLedgerEntryDB.entry_type == "generation",
                    CreditLedgerEntryDB.reference_id == job_id,
                )
                .all()
            )
            assert len(ledger_entries) == 1
            assert ledger_entries[0].amount_microcredits == -10000

            account = (
                db.query(UserCreditAccountDB)
                .filter(UserCreditAccountDB.user_id == user.id)
                .one()
            )
            assert account.balance_microcredits == 10000

    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_current_user, None)
