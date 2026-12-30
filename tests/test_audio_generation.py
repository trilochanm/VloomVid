from decimal import Decimal
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest

from backend.api.app import app
from backend.auth.dependencies import get_current_user
from backend.config import settings
from backend.database.connection import get_db
from backend.database.models import UserDB
from backend.providers.exceptions import VideoProviderError
from backend.services.audio_catalog import (
    estimate_audio_cost,
    get_audio_model,
    list_audio_models,
)
from backend.services.audio_generation_service import AudioGenerationService
from backend.services.credit_service import CreditService, MICROCREDITS_PER_CREDIT


@pytest.fixture
def audio_test_env(db, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "VIDEO_PROVIDER", "mock")
    monkeypatch.setattr(settings, "FAL_KEY", "test-fal-key")
    monkeypatch.setattr(settings, "OUTPUT_DIR", str(tmp_path / "outputs"))
    monkeypatch.setattr(settings, "TARGET_GROSS_MARGIN", Decimal("0.50"))

    user = UserDB(
        id=f"aud-user-{uuid4().hex[:8]}",
        email=f"aud-{uuid4().hex[:8]}@example.com",
        password_hash="unused",
    )
    other_user = UserDB(
        id=f"aud-other-{uuid4().hex[:8]}",
        email=f"aud-other-{uuid4().hex[:8]}@example.com",
        password_hash="unused",
    )
    db.add_all([user, other_user])
    db.commit()

    credit_service = CreditService(db)
    credit_service.grant_credits(
        user_id=user.id,
        amount_microcredits=50 * MICROCREDITS_PER_CREDIT,
        entry_type="grant",
        reference_id=f"seed-{user.id}",
        description="Test credits",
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


def test_audio_catalog_profitability_and_pricing():
    models = list_audio_models()
    assert [m.model for m in models] == [
        "ace-step",
        "ace-step-lyrics",
        "kokoro-hindi",
        "sarvam-bulbul",
        "elevenlabs-indian-tts",
        "elevenlabs-v3-indic",
        "mmaudio-v2",
        "elevenlabs-sfx",
        "minimax-music",
    ]

    for spec in models:
        if spec.billing_unit == "1k_chars":
            for length in (100, 250, 500, 1000, 1500):
                est = estimate_audio_cost(
                    spec,
                    text_length=length,
                    target_gross_margin=Decimal("0.50"),
                )
                assert est.gross_margin_pct >= 50.0, f"{spec.model} {length}ch margin < 50%"
        else:
            for dur in spec.durations_seconds:
                est = estimate_audio_cost(
                    spec,
                    duration_seconds=dur,
                    target_gross_margin=Decimal("0.50"),
                )
                assert est.gross_margin_pct >= 50.0, f"{spec.model} {dur}s margin < 50%"

    assert estimate_audio_cost(get_audio_model("ace-step"), duration_seconds=30).customer_credits == 2
    assert estimate_audio_cost(get_audio_model("ace-step-lyrics"), duration_seconds=30).customer_credits == 2
    assert estimate_audio_cost(get_audio_model("kokoro-hindi"), text_length=250).customer_credits == 1
    assert estimate_audio_cost(get_audio_model("sarvam-bulbul"), text_length=200).customer_credits == 1
    assert estimate_audio_cost(get_audio_model("sarvam-bulbul"), text_length=1000).customer_credits == 5
    assert estimate_audio_cost(get_audio_model("elevenlabs-indian-tts"), text_length=1000).customer_credits == 10
    assert estimate_audio_cost(get_audio_model("elevenlabs-v3-indic"), text_length=1000).customer_credits == 20
    assert estimate_audio_cost(get_audio_model("mmaudio-v2"), duration_seconds=5).customer_credits == 1
    assert estimate_audio_cost(get_audio_model("elevenlabs-sfx"), duration_seconds=10).customer_credits == 4
    assert estimate_audio_cost(get_audio_model("minimax-music"), duration_seconds=60).customer_credits == 7


def test_get_audio_options_filtering_and_fail_closed(audio_test_env, monkeypatch):
    client = audio_test_env["client"]

    all_res = client.get("/api/v1/audio/options")
    assert all_res.status_code == 200
    assert len(all_res.json()["models"]) == 9

    music_res = client.get("/api/v1/audio/options?category=music")
    assert music_res.status_code == 200
    assert {m["model"] for m in music_res.json()["models"]} == {
        "ace-step",
        "ace-step-lyrics",
        "minimax-music",
    }

    voice_res = client.get("/api/v1/audio/options?category=voice")
    assert voice_res.status_code == 200
    assert {m["model"] for m in voice_res.json()["models"]} == {
        "kokoro-hindi",
        "sarvam-bulbul",
        "elevenlabs-indian-tts",
        "elevenlabs-v3-indic",
    }

    sfx_res = client.get("/api/v1/audio/options?category=sfx")
    assert sfx_res.status_code == 200
    assert {m["model"] for m in sfx_res.json()["models"]} == {"mmaudio-v2", "elevenlabs-sfx"}

    # With FAL_KEY set but SARVAM_API_KEY unset, sarvam-bulbul fails closed while fal models stay available
    monkeypatch.setattr(settings, "VIDEO_PROVIDER", "fal")
    monkeypatch.setattr(settings, "FAL_KEY", "test-fal-key")
    monkeypatch.setattr(settings, "SARVAM_API_KEY", "")
    partial_res = client.get("/api/v1/audio/options")
    assert partial_res.status_code == 200
    assert len(partial_res.json()["models"]) == 8
    assert len(partial_res.json()["unavailable_models"]) == 1

    monkeypatch.setattr(settings, "FAL_KEY", "")
    closed_res = client.get("/api/v1/audio/options")
    assert closed_res.status_code == 200
    assert closed_res.json()["models"] == []
    assert len(closed_res.json()["unavailable_models"]) == 9


def test_indian_voice_and_lyrics_models_end_to_end(audio_test_env):
    client = audio_test_env["client"]

    # 1. Kokoro Hindi TTS (Devanagari script)
    hindi_res = client.post(
        "/api/v1/audio",
        json={
            "prompt": "नमस्ते दोस्तों! आज हम एआई से वीडियो और म्यूजिक बनाना सीखेंगे।",
            "model": "kokoro-hindi",
            "language": "hi",
            "voice": "hf_alpha",
            "speed": 1.0,
        },
    )
    assert hindi_res.status_code == 200
    assert hindi_res.json()["category"] == "voice"
    assert hindi_res.json()["charged_credits"] == 1

    # 2. ElevenLabs Indian Multilingual Voice (Tamil)
    tamil_res = client.post(
        "/api/v1/audio",
        json={
            "prompt": "வணக்கம்! புதிய தொழில்நுட்பத்துடன் உங்கள் பிராண்ட் வீடியோக்களை உருவாக்குங்கள்.",
            "model": "elevenlabs-indian-tts",
            "language": "ta",
            "voice": "Aria",
            "speed": 1.0,
        },
    )
    assert tamil_res.status_code == 200
    assert tamil_res.json()["category"] == "voice"
    assert tamil_res.json()["charged_credits"] >= 1

    # 3. ACE-Step Indian Songs (Hindi/Hinglish lyrics + Bollywood tags)
    song_res = client.post(
        "/api/v1/audio",
        json={
            "prompt": "bollywood romantic indie fusion, tabla, bansuri flute",
            "lyrics": "[verse]\nShaam ki hawa mein khushboo teri\n[chorus]\nChal saath mere nayi subah ki ore",
            "model": "ace-step-lyrics",
            "duration_seconds": 30,
            "language": "hi",
        },
    )
    assert song_res.status_code == 200
    assert song_res.json()["category"] == "music"
    assert song_res.json()["charged_credits"] == 2

    # 4. Odia Voiceover via ElevenLabs V3 (Unicode Odia)
    odia_v3_res = client.post(
        "/api/v1/audio",
        json={
            "prompt": "ନମସ୍କାର! ଆଜି ଆମେ ଏଆଇ ସାହାଯ୍ୟରେ ସୁନ୍ଦର ଓଡ଼ିଆ ଭିଡିଓ ଏବଂ ଅଡିଓ ତିଆରି କରିବା।",
            "model": "elevenlabs-v3-indic",
            "language": "or",
            "voice": "Aria",
            "speed": 1.0,
        },
    )
    assert odia_v3_res.status_code == 200
    assert odia_v3_res.json()["category"] == "voice"
    assert odia_v3_res.json()["charged_credits"] >= 1

    # 5. Odia Voiceover via Sarvam Bulbul V3 (Native Odia od-IN)
    odia_sarvam_res = client.post(
        "/api/v1/audio",
        json={
            "prompt": "ନମସ୍କାର, ଓଡ଼ିଶାକୁ ସ୍ୱାଗତ।",
            "model": "sarvam-bulbul",
            "language": "or",
            "voice": "shubh",
            "speed": 1.0,
        },
    )
    assert odia_sarvam_res.status_code == 200
    assert odia_sarvam_res.json()["category"] == "voice"
    assert odia_sarvam_res.json()["charged_credits"] == 1

    # 6. Odia / Sambalpuri Song via ACE-Step Indian Songs
    odia_song_res = client.post(
        "/api/v1/audio",
        json={
            "prompt": "odia folk sambalpuri fusion, dhol, madal, bansuri flute",
            "lyrics": "[verse]\nSuna mo Odisha, mati ra mahaka\n[chorus]\nNacha re nacha re, Sambalpuri taale",
            "model": "ace-step-lyrics",
            "duration_seconds": 30,
            "language": "or",
        },
    )
    assert odia_song_res.status_code == 200
    assert odia_song_res.json()["category"] == "music"
    assert odia_song_res.json()["charged_credits"] == 2

    # 7. Unsupported language rejected cleanly
    bad_lang = client.post(
        "/api/v1/audio",
        json={
            "prompt": "Hello world",
            "model": "kokoro-hindi",
            "language": "ta",
        },
    )
    assert bad_lang.status_code == 400
    assert "not supported" in bad_lang.json()["detail"].lower()


def test_generate_audio_charges_credits_serves_wav_and_enforces_ownership(audio_test_env):
    client = audio_test_env["client"]
    credit_service = audio_test_env["credit_service"]
    user = audio_test_env["user"]

    before_balance = credit_service.get_balance(user.id)

    res = client.post(
        "/api/v1/audio",
        headers={"Idempotency-Key": "idem-aud-001"},
        json={
            "prompt": "Warm chill lo-fi hip hop beat with Rhodes piano, 85 BPM",
            "model": "ace-step",
            "duration_seconds": 60,
            "instrumental": True,
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "completed"
    assert data["model"] == "ace-step"
    assert data["charged_credits"] == 3  # 60s * $0.0002 = $0.012 -> 50% margin = 2.4 -> ceil 3 cr
    assert data["audio_url"] == f"/api/v1/audio/{data['job_id']}/file"

    after_balance = credit_service.get_balance(user.id)
    assert before_balance - after_balance == 3 * MICROCREDITS_PER_CREDIT

    # Idempotent replay does not double-charge
    replay = client.post(
        "/api/v1/audio",
        headers={"Idempotency-Key": "idem-aud-001"},
        json={
            "prompt": "Warm chill lo-fi hip hop beat with Rhodes piano, 85 BPM",
            "model": "ace-step",
            "duration_seconds": 60,
            "instrumental": True,
        },
    )
    assert replay.status_code == 200
    assert replay.json()["job_id"] == data["job_id"]
    assert credit_service.get_balance(user.id) == after_balance

    # Owner can stream/download the WAV file
    file_res = client.get(data["audio_url"])
    assert file_res.status_code == 200
    assert file_res.headers["content-type"].startswith("audio/wav")
    assert file_res.content[:4] == b"RIFF"

    # Owner can list jobs
    list_res = client.get("/api/v1/audio")
    assert list_res.status_code == 200
    assert any(j["job_id"] == data["job_id"] for j in list_res.json()["jobs"])

    # Another user cannot access the job or audio file
    audio_test_env["active_user"]["user"] = audio_test_env["other_user"]
    assert client.get(f"/api/v1/audio/{data['job_id']}").status_code == 404
    assert client.get(data["audio_url"]).status_code == 404


def test_minimax_music_requires_lyrics(audio_test_env):
    client = audio_test_env["client"]
    res = client.post(
        "/api/v1/audio",
        json={
            "prompt": "Upbeat indie pop commercial track with acoustic guitar",
            "model": "minimax-music",
            "duration_seconds": 60,
        },
    )
    assert res.status_code == 400
    assert "lyrics" in res.json()["detail"].lower()


def test_generate_audio_refunds_credits_on_provider_failure(audio_test_env):
    db = audio_test_env["db"]
    user = audio_test_env["user"]
    credit_service = audio_test_env["credit_service"]

    class _FailingProvider:
        def generate(self, **_kwargs):
            raise VideoProviderError("Simulated fal.ai audio timeout")

    before_balance = credit_service.get_balance(user.id)
    service = AudioGenerationService(db, provider=_FailingProvider())

    with pytest.raises(VideoProviderError):
        service.generate_audio(
            user_id=user.id,
            prompt="Deep trailer bass impact",
            model="elevenlabs-sfx",
            duration_seconds=10,
        )

    assert credit_service.get_balance(user.id) == before_balance
    jobs = service.list_jobs_for_user(user.id)
    assert jobs[0].status == "failed"
    assert "Simulated fal.ai" in (jobs[0].error or "")
