from __future__ import annotations

from datetime import datetime
from pydantic import BaseModel, Field


class ImageModelOptionResponse(BaseModel):
    provider: str
    model: str
    name: str
    tier_badge: str
    description: str
    supported_aspect_ratios: list[str]
    supported_quality_tiers: list[str]
    max_num_images: int
    estimated_credits_by_tier: dict[str, int]
    within_job_budget: bool


class ImageOptionsResponse(BaseModel):
    models: list[ImageModelOptionResponse]
    unavailable_models: list[str] = Field(default_factory=list)


class ImageCreateRequest(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=2000)
    model: str = Field(default="flux-schnell")
    aspect_ratio: str = Field(default="1:1")
    quality_tier: str = Field(default="standard")
    num_images: int = Field(default=1, ge=1, le=4)
    negative_prompt: str | None = Field(default=None, max_length=1000)


class ImageJobResponse(BaseModel):
    job_id: str
    status: str
    provider: str
    model: str
    prompt: str
    aspect_ratio: str
    quality_tier: str
    num_images: int
    width: int | None = None
    height: int | None = None
    charged_credits: int
    image_urls: list[str] = Field(default_factory=list)
    latency_ms: int | None = None
    error: str | None = None
    created_at: datetime
    completed_at: datetime | None = None


class ImageJobListResponse(BaseModel):
    jobs: list[ImageJobResponse]
