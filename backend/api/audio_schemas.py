from __future__ import annotations

from datetime import datetime
from pydantic import BaseModel, Field


class AudioLanguageOption(BaseModel):
    code: str
    label: str


class AudioVoiceOption(BaseModel):
    id: str
    label: str


class AudioModelOptionResponse(BaseModel):
    provider: str
    model: str
    name: str
    category: str
    billing_unit: str = "second"
    tier_badge: str
    description: str
    durations_seconds: list[int]
    estimated_credits_by_duration: dict[str, int]
    estimated_credits_per_1k_chars: int | None = None
    supports_instrumental: bool = False
    supports_lyrics: bool = False
    requires_lyrics: bool = False
    supports_loop: bool = False
    supported_languages: list[AudioLanguageOption] = Field(default_factory=list)
    voices: list[AudioVoiceOption] = Field(default_factory=list)
    default_voice: str | None = None
    within_job_budget: bool = True


class AudioOptionsResponse(BaseModel):
    models: list[AudioModelOptionResponse]
    unavailable_models: list[str] = Field(default_factory=list)


class AudioCreateRequest(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=2000)
    model: str = Field(default="ace-step")
    duration_seconds: int | None = Field(default=None, ge=1, le=240)
    lyrics: str | None = Field(default=None, max_length=3000)
    instrumental: bool = False
    loop: bool = False
    language: str | None = Field(default=None, max_length=16)
    voice: str | None = Field(default=None, max_length=64)
    speed: float | None = Field(default=None, ge=0.5, le=2.0)


class AudioJobResponse(BaseModel):
    job_id: str
    status: str
    category: str
    provider: str
    model: str
    prompt: str
    duration_seconds: int
    charged_credits: int
    audio_url: str | None = None
    latency_ms: int | None = None
    error: str | None = None
    created_at: datetime
    completed_at: datetime | None = None


class AudioJobListResponse(BaseModel):
    jobs: list[AudioJobResponse]
