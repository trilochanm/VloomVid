from pathlib import Path
from unittest.mock import MagicMock, patch
import pytest

from backend.config import settings
from backend.providers.fal import FalVideoProvider
from backend.providers.model import VideoModel
from backend.providers.registry import get_model
from backend.worker import _model_for_job


@pytest.fixture
def fal_credentials():
    with patch.object(settings, "FAL_KEY", "test-fal-key-12345"):
        yield


def test_fal_heygen_avatar_argument_building_success(fal_credentials):
    """
    Verify that for a Fal-hosted HeyGen avatar endpoint:
    - 'avatar' is extracted from generation_settings
    - 'prompt' is passed cleanly
    - fixed 'duration' is omitted (speech-driven duration)
    """
    model = VideoModel(
        name="fal-heygen-avatar5",
        provider="fal",
        fal_model_id="fal-ai/heygen/avatar5/digital-twin",
        supports_text_to_video=True,
        supports_audio=True,
        supported_durations=(5, 10, 15, 30),
    )
    provider = FalVideoProvider(model)

    args = provider._build_generation_arguments(
        prompt="Welcome to PRISMXP video platform.",
        duration_seconds=5,
        generation_settings={"avatar": "Abigail Office Front"},
    )

    assert args["prompt"] == "Welcome to PRISMXP video platform."
    assert args["avatar"] == "Abigail Office Front"
    assert "duration" not in args  # Fixed duration omitted for HeyGen digital twin


def test_fal_heygen_avatar_with_voice_and_audio(fal_credentials):
    """
    Verify optional voice and audio_url are included when provided.
    """
    model = VideoModel(
        name="fal-heygen-avatar5",
        provider="fal",
        fal_model_id="fal-ai/heygen/avatar5/digital-twin",
        supports_text_to_video=True,
        supports_audio=True,
    )
    provider = FalVideoProvider(model)

    args = provider._build_generation_arguments(
        prompt="Speech with custom voice.",
        duration_seconds=10,
        generation_settings={
            "avatar": "Ann Doctor Standing",
            "voice": "Ann - IA",
            "audio_url": "https://cdn.example.com/audio/voice.mp3",
        },
    )

    assert args["avatar"] == "Ann Doctor Standing"
    assert args["voice"] == "Ann - IA"
    assert args["audio_url"] == "https://cdn.example.com/audio/voice.mp3"
    assert "duration" not in args


def test_fal_heygen_avatar_default_from_adapter_config(fal_credentials):
    """
    Verify default avatar and voice configured in adapter_config are used
    when not explicitly supplied in generation_settings.
    """
    model = VideoModel(
        name="fal-heygen-avatar5-configured",
        provider="fal",
        fal_model_id="fal-ai/heygen/avatar5/digital-twin",
        supports_text_to_video=True,
        supports_audio=True,
        adapter_config={
            "default_avatar": "Default Corporate Avatar",
            "default_voice": "Default Voice - En",
        },
    )
    provider = FalVideoProvider(model)

    args = provider._build_generation_arguments(
        prompt="Testing default avatar propagation.",
        duration_seconds=5,
        generation_settings={},
    )

    assert args["avatar"] == "Default Corporate Avatar"
    assert args["voice"] == "Default Voice - En"
    assert "duration" not in args


def test_fal_heygen_avatar_missing_avatar_raises_error(fal_credentials):
    """
    Negative Test:
    Verify that if neither generation_settings nor adapter_config provides an avatar,
    the provider raises a clear, actionable ValueError instead of sending an invalid request.
    """
    model = VideoModel(
        name="fal-heygen-avatar5",
        provider="fal",
        fal_model_id="fal-ai/heygen/avatar5/digital-twin",
        supports_text_to_video=True,
        supports_audio=True,
    )
    provider = FalVideoProvider(model)

    with pytest.raises(ValueError, match="requires an 'avatar' identifier"):
        provider._build_generation_arguments(
            prompt="Prompt without avatar",
            duration_seconds=5,
            generation_settings={},
        )


def test_wan_and_kling_regression_preserves_duration_and_excludes_avatar(fal_credentials):
    """
    Negative & Regression Test:
    Verify strict regression safety:
    - WAN preserves 'duration': '5'
    - Kling preserves 'duration': '5' and sends 'image_url'
    - Neither WAN nor Kling includes 'avatar' or 'voice'
    """
    wan_model = get_model("wan")
    wan_provider = FalVideoProvider(wan_model)

    wan_args = wan_provider._build_generation_arguments(
        prompt="A sunset over the ocean.",
        duration_seconds=5,
        generation_settings={"resolution": "720p", "aspect_ratio": "16:9"},
    )

    assert wan_args["prompt"] == "A sunset over the ocean."
    assert wan_args["duration"] == "5"
    assert wan_args["resolution"] == "720p"
    assert wan_args["aspect_ratio"] == "16:9"
    assert "avatar" not in wan_args
    assert "voice" not in wan_args

    kling_model = get_model("kling")
    kling_provider = FalVideoProvider(kling_model)
    kling_args = kling_provider._build_generation_arguments(
        prompt="Animate this photo.",
        duration_seconds=5,
        image_url="https://cdn.example.com/input.png",
        generation_settings={},
    )
    assert kling_args["prompt"] == "Animate this photo."
    assert kling_args["duration"] == "5"
    assert kling_args["image_url"] == "https://cdn.example.com/input.png"
    assert "avatar" not in kling_args
    assert "voice" not in kling_args


def test_fal_heygen_full_generate_mocked(fal_credentials, tmp_path):
    """
    End-to-end test of FalVideoProvider.generate() for HeyGen digital twin
    with mocked fal_client.subscribe and mocked download.
    """
    model = VideoModel(
        name="fal-heygen-avatar5",
        provider="fal",
        fal_model_id="fal-ai/heygen/avatar5/digital-twin",
        supports_text_to_video=True,
        supports_audio=True,
    )
    provider = FalVideoProvider(model)

    mock_result = {
        "video": {
            "url": "https://v3b.fal.media/files/sample_avatar.mp4",
            "content_type": "video/mp4",
            "file_size": 1024,
        }
    }

    output_file = tmp_path / "avatar_video.mp4"

    with patch("fal_client.subscribe", return_value=mock_result) as mock_subscribe, \
         patch.object(provider, "_download_video") as mock_download:
        
        # Simulate video file creation on disk
        def fake_download(url, output):
            output.write_bytes(b"dummy mp4 video bytes")

        mock_download.side_effect = fake_download

        res = provider.generate(
            prompt="Hello from digital twin test.",
            output_path=str(output_file),
            duration_seconds=10,
            generation_settings={"avatar": "Abigail Office Front"},
        )

        assert res == str(output_file)
        assert output_file.exists()
        assert output_file.read_bytes() == b"dummy mp4 video bytes"

        # Verify exact arguments passed to fal_client.subscribe
        mock_subscribe.assert_called_once()
        called_model_id, called_kwargs = mock_subscribe.call_args[0][0], mock_subscribe.call_args[1]
        assert called_model_id == "fal-ai/heygen/avatar5/digital-twin"
        sent_arguments = called_kwargs["arguments"]
        assert sent_arguments["avatar"] == "Abigail Office Front"
        assert sent_arguments["prompt"] == "Hello from digital twin test."
        assert "duration" not in sent_arguments


def test_worker_model_for_job_with_managed_model_resolution():
    """
    Verify that _model_for_job safely resolves adapter_config from ManagedVideoModelDB
    when a database session is provided.
    """
    mock_db = MagicMock()
    mock_managed = MagicMock()
    mock_managed.id = "managed-fal-avatar"
    mock_managed.provider_id = "fal"
    mock_managed.external_model_id = "fal-ai/heygen/avatar5/digital-twin"
    mock_managed.external_image_model_id = None
    mock_managed.supported_durations = [5, 10, 15, 30]
    mock_managed.supported_resolutions = ["720p", "1080p"]
    mock_managed.supported_aspect_ratios = ["16:9", "9:16"]
    mock_managed.generation_modes = ["text-to-video"]
    mock_managed.supports_audio = True
    mock_managed.supports_dialogue = True
    mock_managed.supports_reference_images = False
    mock_managed.adapter_config = {"default_avatar": "Abigail Office Front"}

    mock_db.scalar.return_value = mock_managed

    resolved = _model_for_job(
        provider="fal",
        model_id="managed-fal-avatar",
        db=mock_db,
    )

    assert resolved.name == "managed-fal-avatar"
    assert resolved.provider == "fal"
    assert resolved.fal_model_id == "fal-ai/heygen/avatar5/digital-twin"
    assert resolved.adapter_config == {"default_avatar": "Abigail Office Front"}
    assert resolved.supports_audio is True


def test_worker_model_for_job_when_no_managed_record_exists():
    """
    Negative Test:
    Verify that if a model is not in baseline and not in ManagedVideoModelDB,
    _model_for_job safely falls back to default VideoModel without error.
    """
    mock_db = MagicMock()
    mock_db.scalar.return_value = None  # No matching record in DB

    resolved = _model_for_job(
        provider="fal",
        model_id="custom-external-model",
        db=mock_db,
    )

    assert resolved.name == "custom-external-model"
    assert resolved.provider == "fal"
    assert resolved.fal_model_id == "custom-external-model"
    assert resolved.adapter_config == {}


def test_worker_model_for_job_when_managed_table_absent_db_error():
    """
    Negative & Resilience Test:
    Verify that if querying ManagedVideoModelDB raises an OperationalError (e.g. unmigrated table),
    _model_for_job catches the exception gracefully and falls back to standard baseline behavior.
    """
    mock_db = MagicMock()
    mock_db.scalar.side_effect = Exception("sqlite3.OperationalError: no such table: managed_video_models")

    # 1. Baseline model resolution works without ever querying or crashing on DB error
    wan_resolved = _model_for_job(
        provider="fal",
        model_id="wan",
        db=mock_db,
    )
    assert wan_resolved.name == "wan"
    mock_db.scalar.assert_not_called()

    # 2. Non-baseline model catches the DB exception and returns safe fallback VideoModel
    custom_resolved = _model_for_job(
        provider="fal",
        model_id="unknown-provider-endpoint",
        db=mock_db,
    )
    assert custom_resolved.name == "unknown-provider-endpoint"
    assert custom_resolved.provider == "fal"
    assert custom_resolved.adapter_config == {}


def test_worker_model_for_job_unexpected_db_error_is_raised():
    """
    Negative Test:
    Verify that unexpected database errors (e.g. database is locked, connection failure)
    are NOT silently swallowed into a fallback model, but are re-raised so the worker
    can handle them safely according to worker failure/retry conventions.
    """
    from sqlalchemy.exc import OperationalError

    mock_db = MagicMock()
    mock_db.scalar.side_effect = OperationalError("SELECT * FROM managed_video_models", {}, Exception("database is locked"))

    with pytest.raises(OperationalError, match="database is locked"):
        _model_for_job(
            provider="fal",
            model_id="custom-external-model",
            db=mock_db,
        )


def test_worker_model_for_job_sqlalchemy_nosuchtable_fallback():
    """
    Resilience Test:
    Verify that when NoSuchTableError is raised by SQLAlchemy on an unmigrated schema,
    _model_for_job logs a debug message and safely falls back to standard default VideoModel.
    """
    from sqlalchemy.exc import NoSuchTableError

    mock_db = MagicMock()
    mock_db.scalar.side_effect = NoSuchTableError("Table managed_video_models does not exist")

    resolved = _model_for_job(
        provider="fal",
        model_id="custom-unmigrated-endpoint",
        db=mock_db,
    )

    assert resolved.name == "custom-unmigrated-endpoint"
    assert resolved.provider == "fal"
    assert resolved.adapter_config == {}


def test_worker_model_for_job_unrelated_missing_table_raises_error():
    """
    Regression Test:
    Verify that an unrelated missing table error (e.g. no such table: video_jobs)
    is re-raised and does NOT trigger fallback to default VideoModel.
    """
    from sqlalchemy.exc import OperationalError

    mock_db = MagicMock()
    mock_db.scalar.side_effect = OperationalError(
        "SELECT * FROM video_jobs", {}, Exception("no such table: video_jobs")
    )

    with pytest.raises(OperationalError, match="no such table: video_jobs"):
        _model_for_job(
            provider="fal",
            model_id="custom-external-model",
            db=mock_db,
        )
