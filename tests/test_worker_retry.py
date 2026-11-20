

from pathlib import Path
from unittest.mock import Mock

import pytest
from pydantic import ValidationError

from backend.config import Settings, settings
from backend.models.video_job import JobStatus
from backend.providers.model import VideoModel
from backend.providers.registry import get_model
from backend.providers.exceptions import (
    VideoProviderQuotaError,
    VideoProviderTimeoutError,

)
from backend.services.job_manager import JobManager
from backend.worker import VideoWorker
from backend.services.video_service import VideoService



class RetryMockVideoService:
    """Fail temporarily a specified number of times, then succeed."""

    def __init__(self, failures_before_success: int, output_dir: Path):
        self.failures_before_success = failures_before_success
        self.attempts = 0
        self.output_dir = output_dir
        self.model = None
        self.duration_seconds = None

    def generate(
        self,
        prompt: str,
        *,
        model: VideoModel,
        duration_seconds: float,
    ) -> str:
        self.attempts += 1
        self.model = model
        self.duration_seconds = duration_seconds

        if self.attempts <= self.failures_before_success:
            raise VideoProviderTimeoutError(
                "Simulated temporary provider timeout."
            )

        self.output_dir.mkdir(parents=True, exist_ok=True)
        output_path = self.output_dir / "retry_test_video.mp4"
        output_path.write_bytes(b"MOCK RETRY VIDEO")

        return str(output_path)


class QuotaMockVideoService:
    """Simulate an exhausted provider quota."""

    def __init__(self):
        self.attempts = 0

    def generate(
        self,
        prompt: str,
        *,
        model: VideoModel,
        duration_seconds: float,
    ) -> str:
        self.attempts += 1
        raise VideoProviderQuotaError(
            "Simulated provider quota exhausted."
        )


class SubmittedThenTimeoutVideoService(VideoService):
    def __init__(self):
        self.attempts = 0
        self.generation_settings = None

    def generate(
        self,
        prompt,
        *,
        model,
        duration_seconds,
        on_provider_request=None,
        allow_fallback=True,
        **kwargs,
    ):
        self.attempts += 1
        self.generation_settings = kwargs.get("generation_settings")
        on_provider_request("fal-request-123")
        raise VideoProviderTimeoutError(
            "Timed out after fal accepted the request."
        )


def create_test_job(db):
    """Create a job with all fields required by JobManager."""
    return JobManager(db=db).create_job(
        user_id="retry-test-user",
        prompt="Create a cinematic promotional video.",
        provider="fal",
        model="fal-ai/wan-25-preview/text-to-video",
        duration_seconds=5,
    )


def test_retry_then_success(db, tmp_path):
    """Two timeouts should be retried, then the job should succeed."""
    video_service = RetryMockVideoService(
        failures_before_success=2,
        output_dir=tmp_path / "outputs",
    )

    worker = VideoWorker(
        db=db,
        video_service=video_service,
        max_retries=2,
        retry_delay=0,
    )

    job = create_test_job(db)
    result = worker.process(job.id)

    assert result.status == JobStatus.COMPLETED
    assert video_service.attempts == 3
    assert result.output_path is not None
    assert Path(result.output_path).is_file()
    assert video_service.model is get_model("wan")
    assert video_service.duration_seconds == 5


def test_quota_failure_not_retried(db):
    """Quota errors should fail immediately without retrying."""
    video_service = QuotaMockVideoService()

    worker = VideoWorker(
        db=db,
        video_service=video_service,
        max_retries=2,
        retry_delay=0,
    )

    job = create_test_job(db)
    result = worker.process(job.id)

    assert result.status == JobStatus.FAILED
    assert video_service.attempts == 1
    assert result.error is not None
    assert "quota" in result.error.lower()


def test_provider_accepted_request_is_not_retried(db):
    video_service = SubmittedThenTimeoutVideoService()
    generation_settings = {
        "resolution": "720p",
        "aspect_ratio": "16:9",
        "generate_audio": True,
    }
    job = JobManager(db=db).create_job_with_id(
        job_id="seedance-worker-settings-test",
        user_id="retry-test-user",
        prompt="Create a cinematic promotional video.",
        provider="fal",
        model="bytedance/seedance-2.5/text-to-video",
        duration_seconds=4,
        generation_settings=generation_settings,
    )

    result = VideoWorker(
        db=db,
        video_service=video_service,
        max_retries=2,
        retry_delay=0,
    ).process(job.id)

    assert result.status == JobStatus.FAILED
    assert result.provider_request_id == "fal-request-123"
    assert video_service.attempts == 1
    assert video_service.generation_settings == generation_settings


def test_video_duration_default_is_valid():
    config = Settings(_env_file=None)

    assert config.DEFAULT_VIDEO_DURATION == 5

    with pytest.raises(ValidationError):
        Settings(DEFAULT_VIDEO_DURATION=0, _env_file=None)


def test_video_service_passes_default_duration(monkeypatch, tmp_path):
    config = Settings(_env_file=None)
    monkeypatch.setattr(
        settings,
        "DEFAULT_VIDEO_DURATION",
        config.DEFAULT_VIDEO_DURATION,
    )
    monkeypatch.setattr(settings, "OUTPUT_DIR", str(tmp_path))

    router = Mock()
    router.select_model.return_value = get_model("wan")
    provider = Mock()
    provider.generate.return_value = str(tmp_path / "default.mp4")
    monkeypatch.setattr(
        "backend.services.video_service.VideoProviderFactory.create",
        lambda **kwargs: provider,
    )

    VideoService(router=router).generate(
        prompt="A test video",
    )

    assert router.select_model.call_args.kwargs["duration_seconds"] == 5
    assert provider.generate.call_args.kwargs["duration_seconds"] == 5
