from decimal import Decimal
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest

from backend.api import avatar_routes
from backend.api.app import app
from backend.auth.dependencies import get_current_user
from backend.config import settings
from backend.database.connection import get_db
from backend.database.models import UserDB
from backend.providers.exceptions import VideoProviderError
from backend.providers.fal_audio import _minimal_wav_bytes
from backend.providers.fal_image import _minimal_png_bytes
from backend.services.avatar_catalog import (
    estimate_avatar_cost,
    get_avatar_model,
    list_avatar_models,
)
from backend.services.avatar_generation_service import AvatarGenerationService
from backend.services.credit_service import CreditService, MICROCREDITS_PER_CREDIT


@pytest.fixture
def avatar_test_env(db, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "VIDEO_PROVIDER", "mock")
    monkeypatch.setattr(settings, "FAL_KEY", "test-fal-key")
    monkeypatch.setattr(settings, "OUTPUT_DIR", str(tmp_path / "outputs"))
    monkeypatch.setattr(settings, "TARGET_GROSS_MARGIN", Decimal("0.50"))
    monkeypatch.setattr(settings, "VIDEO_MAX_JOB_COST_USD", 10.0)

    # Run background processing on the isolated test DB session
    monkeypatch.setattr(
        avatar_routes,
        "run_avatar_job_background",
        lambda job_id: AvatarGenerationService(db).process_job(job_id),
    )

    user = UserDB(
        id=f"avt-user-{uuid4().hex[:8]}",
        email=f"avt-{uuid4().hex[:8]}@example.com",
        password_hash="unused",
    )
    other_user = UserDB(
        id=f"avt-other-{uuid4().hex[:8]}",
        email=f"avt-other-{uuid4().hex[:8]}@example.com",
        password_hash="unused",
    )
    db.add_all([user, other_user])
    db.commit()

    credit_service = CreditService(db)
    credit_service.grant_credits(
        user_id=user.id,
        amount_microcredits=500 * MICROCREDITS_PER_CREDIT,
        entry_type="grant",
        reference_id=f"seed-{user.id}",
        description="Test avatar credits",
    )

    active_user = {"user": user}

    def _override_db():
        yield db

    def _override_user():
        return active_user["user"]

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_current_user] = _override_user
    try:
        yield {
            "client": TestClient(app),
            "db": db,
            "user": user,
            "other_user": other_user,
            "active_user": active_user,
            "credit_service": credit_service,
        }
    finally:
        app.dependency_overrides.clear()


def test_avatar_catalog_profitability_and_pricing():
    models = list_avatar_models()
    assert [m.model for m in models] == [
        "kling-avatar-standard",
        "veed-fabric",
        "kling-avatar-pro",
    ]

    for spec in models:
        resolutions = spec.supported_resolutions or (None,)
        for res in resolutions:
            for dur in spec.durations_seconds:
                est = estimate_avatar_cost(
                    spec,
                    duration_seconds=dur,
                    resolution=res,
                    target_gross_margin=Decimal("0.50"),
                )
                assert est.gross_margin_pct >= 50.0, f"{spec.model} {res} {dur}s margin < 50%"

    assert estimate_avatar_cost(get_avatar_model("kling-avatar-standard"), duration_seconds=5).customer_credits == 57
    assert estimate_avatar_cost(get_avatar_model("veed-fabric"), duration_seconds=5, resolution="480p").customer_credits == 80
    assert estimate_avatar_cost(get_avatar_model("veed-fabric"), duration_seconds=5, resolution="720p").customer_credits == 150
    assert estimate_avatar_cost(get_avatar_model("kling-avatar-pro"), duration_seconds=5).customer_credits == 115


def test_get_avatar_options_and_fail_closed(avatar_test_env, monkeypatch):
    client = avatar_test_env["client"]

    res = client.get("/api/v1/avatars/options?resolution=480p")
    assert res.status_code == 200
    body = res.json()
    assert len(body["models"]) == 3
    assert len(body["voice_models"]) >= 3

    monkeypatch.setattr(settings, "VIDEO_PROVIDER", "fal")
    monkeypatch.setattr(settings, "FAL_KEY", "")
    closed = client.get("/api/v1/avatars/options")
    assert closed.status_code == 200
    assert closed.json()["models"] == []
    assert len(closed.json()["unavailable_models"]) == 3


def test_script_to_avatar_odia_e2e_and_ownership(avatar_test_env):
    client = avatar_test_env["client"]
    credit_service = avatar_test_env["credit_service"]
    user = avatar_test_env["user"]

    before = credit_service.get_balance(user.id)
    png_bytes = _minimal_png_bytes(8, 8)

    res = client.post(
        "/api/v1/avatars",
        headers={"Idempotency-Key": "idem-avt-001"},
        files={"image": ("portrait.png", png_bytes, "image/png")},
        data={
            "model": "kling-avatar-standard",
            "input_mode": "script",
            "script": "ନମସ୍କାର! ଆମ ବ୍ରାଣ୍ଡକୁ ସ୍ୱାଗତ।",
            "tts_model": "elevenlabs-v3-indic",
            "language": "or",
            "voice": "Aria",
            "duration_seconds": "5",
        },
    )
    assert res.status_code == 200
    created = res.json()
    job_id = created["job_id"]

    # Poll completed job (TestClient runs BackgroundTasks synchronously)
    status_res = client.get(f"/api/v1/avatars/{job_id}")
    assert status_res.status_code == 200
    completed = status_res.json()
    assert completed["status"] == "completed"
    assert completed["video_url"] == f"/api/v1/avatars/{job_id}/file"

    after = credit_service.get_balance(user.id)
    assert before - after == completed["charged_credits"] * MICROCREDITS_PER_CREDIT

    # Idempotent replay does not double-charge
    replay = client.post(
        "/api/v1/avatars",
        headers={"Idempotency-Key": "idem-avt-001"},
        files={"image": ("portrait.png", png_bytes, "image/png")},
        data={
            "model": "kling-avatar-standard",
            "input_mode": "script",
            "script": "ନମସ୍କାର! ଆମ ବ୍ରାଣ୍ଡକୁ ସ୍ୱାଗତ।",
            "tts_model": "elevenlabs-v3-indic",
            "language": "or",
            "voice": "Aria",
            "duration_seconds": "5",
        },
    )
    assert replay.status_code == 200
    assert replay.json()["job_id"] == job_id
    assert credit_service.get_balance(user.id) == after

    # Owner can download the MP4
    file_res = client.get(completed["video_url"])
    assert file_res.status_code == 200
    assert file_res.headers["content-type"] == "video/mp4"
    assert b"ftypmp42" in file_res.content

    # Another user cannot access the job or MP4
    avatar_test_env["active_user"]["user"] = avatar_test_env["other_user"]
    assert client.get(f"/api/v1/avatars/{job_id}").status_code == 404
    assert client.get(completed["video_url"]).status_code == 404


def test_audio_upload_to_avatar_e2e(avatar_test_env):
    client = avatar_test_env["client"]
    png_bytes = _minimal_png_bytes(8, 8)
    wav_bytes = _minimal_wav_bytes(0.5)

    res = client.post(
        "/api/v1/avatars",
        files={
            "image": ("host.png", png_bytes, "image/png"),
            "audio": ("voice.wav", wav_bytes, "audio/wav"),
        },
        data={
            "model": "veed-fabric",
            "input_mode": "audio",
            "resolution": "480p",
            "duration_seconds": "5",
        },
    )
    assert res.status_code == 200
    job_id = res.json()["job_id"]

    poll = client.get(f"/api/v1/avatars/{job_id}")
    assert poll.status_code == 200
    assert poll.json()["status"] == "completed"
    assert poll.json()["resolution"] == "480p"
    assert poll.json()["charged_credits"] == 80


def test_avatar_refunds_credits_on_provider_failure(avatar_test_env, tmp_path):
    db = avatar_test_env["db"]
    user = avatar_test_env["user"]
    credit_service = avatar_test_env["credit_service"]

    portrait = tmp_path / "p.png"
    portrait.write_bytes(_minimal_png_bytes(8, 8))
    voice_file = tmp_path / "v.wav"
    voice_file.write_bytes(_minimal_wav_bytes(0.5))

    class _FailingAvatarProvider:
        def generate(self, **_kwargs):
            raise VideoProviderError("Simulated fal.ai avatar error")

    before = credit_service.get_balance(user.id)
    service = AvatarGenerationService(db, avatar_provider=_FailingAvatarProvider())
    job = service.create_job(
        user_id=user.id,
        model="kling-avatar-standard",
        input_mode="audio",
        image_path=str(portrait),
        audio_path=str(voice_file),
        duration_seconds=5,
    )
    # Deducted on queue
    assert credit_service.get_balance(user.id) < before

    processed = service.process_job(job.id)
    assert processed is not None
    assert processed.status == "failed"
    assert "Simulated fal.ai" in (processed.error or "")
    # Automatically refunded 100%
    assert credit_service.get_balance(user.id) == before
