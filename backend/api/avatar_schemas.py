from __future__ import annotations

from datetime import datetime
from pydantic import BaseModel, Field

from backend.api.audio_schemas import AudioModelOptionResponse


class AvatarModelOptionResponse(BaseModel):
    provider: str
    model: str
    name: str
    tier_badge: str
    description: str
    supported_resolutions: list[str] = Field(default_factory=list)
    durations_seconds: list[int]
    estimated_credits_by_duration: dict[str, int]
    within_job_budget: bool = True


class AvatarOptionsResponse(BaseModel):
    models: list[AvatarModelOptionResponse]
    voice_models: list[AudioModelOptionResponse] = Field(default_factory=list)
    unavailable_models: list[str] = Field(default_factory=list)


class AvatarJobResponse(BaseModel):
    job_id: str
    status: str
    provider: str
    model: str
    input_mode: str
    resolution: str | None = None
    duration_seconds: int
    charged_credits: int
    video_url: str | None = None
    latency_ms: int | None = None
    error: str | None = None
    created_at: datetime
    completed_at: datetime | None = None


class AvatarJobListResponse(BaseModel):
    jobs: list[AvatarJobResponse]
