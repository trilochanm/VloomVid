from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field, field_validator

from backend.models.video_job import JobStatus


class VideoCreateRequest(BaseModel):
    prompt: str = Field(
        ...,
        min_length=1,
        max_length=5000,
        description="Prompt describing the video to generate.",
    )

    provider: str = Field(
        ...,
        min_length=1,
        max_length=100,
        description="AI provider to use for generation.",
    )

    model: str = Field(
        ...,
        min_length=1,
        max_length=200,
        description="AI model to use for generation.",
    )

    duration_seconds: int = Field(
        ...,
        gt=0,
        le=60,
        description="Requested video duration in seconds.",
    )
    resolution: str | None = None
    aspect_ratio: str | None = None
    generate_audio: bool | None = None
    brand_logo_id: str | None = Field(
        default=None,
        max_length=120,
        description="Optional uploaded brand logo identifier to overlay onto the finished video.",
    )
    brand_logo_position: str | None = Field(
        default=None,
        max_length=32,
        description="Corner placement for brand logo overlay (top-right, top-left, bottom-right, bottom-left).",
    )
    idempotency_key: str | None = Field(
        default=None,
        max_length=200,
        description="Optional client idempotency key to prevent duplicate submissions.",
    )

    @field_validator("prompt")
    @classmethod
    def prompt_must_not_be_blank(cls, value: str) -> str:
        prompt = value.strip()
        if not prompt:
            raise ValueError("Prompt must not be blank.")
        return prompt


class VideoCreateResponse(BaseModel):
    job_id: str
    status: JobStatus
    provider: str
    model: str

    customer_value_usd: Decimal
    charged_credits: float
    estimated_cost_usd: Decimal | None = None
    cost_status: str = "estimated"


class CustomerVideoCreateResponse(BaseModel):
    job_id: str
    status: JobStatus
    provider: str
    model: str
    charged_credits: float


class BrandLogoUploadResponse(BaseModel):
    logo_id: str


class VideoModelOptionResponse(BaseModel):
    mode: str
    provider: str
    model: str
    name: str
    durations_seconds: list[int]
    estimated_credits_by_duration: dict[str, float]
    estimated_cost_usd_by_duration: dict[str, Decimal]
    supported_resolutions: list[str] = Field(default_factory=list)
    supported_aspect_ratios: list[str] = Field(default_factory=list)
    supports_audio: bool = False
    pricing_source: str | None = None
    within_job_budget: bool = True


class CustomerVideoModelOptionResponse(BaseModel):
    mode: str
    provider: str
    model: str
    name: str
    durations_seconds: list[int]
    estimated_credits_by_duration: dict[str, float]
    supported_resolutions: list[str] = Field(default_factory=list)
    supported_aspect_ratios: list[str] = Field(default_factory=list)
    supports_audio: bool = False
    within_job_budget: bool = True


class VideoOptionsResponse(BaseModel):
    models: list[VideoModelOptionResponse]
    unavailable_models: list[str] = Field(default_factory=list)


class CustomerVideoOptionsResponse(BaseModel):
    models: list[CustomerVideoModelOptionResponse]
    unavailable_models: list[str] = Field(default_factory=list)


class VideoStatusResponse(BaseModel):
    job_id: str
    status: JobStatus
    prompt: str
    provider: str
    model: str

    output_path: str | None = None
    error: str | None = None
    estimated_cost_usd: Decimal | None = None
    actual_cost_usd: Decimal | None = None
    cost_status: str = "unavailable"
    provider_request_id: str | None = None
    provider_usage_quantity: Decimal | None = None
    provider_usage_unit: str | None = None
    latency_ms: int | None = None
    generation_settings: dict[str, object] = Field(default_factory=dict)

    created_at: datetime | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None


class CustomerVideoStatusResponse(BaseModel):
    job_id: str
    status: JobStatus
    prompt: str
    provider: str
    model: str

    output_path: str | None = None
    error: str | None = None
    latency_ms: int | None = None
    generation_settings: dict[str, object] = Field(default_factory=dict)

    created_at: datetime | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None


class CustomerCreditLedgerEntryResponse(BaseModel):
    id: str
    amount_credits: float
    amount_microcredits: int
    entry_type: str
    reference_id: str | None = None
    description: str | None = None
    created_at: datetime


class CustomerPlanPriceResponse(BaseModel):
    billing_interval: str
    amount_cents: int
    currency: str
    monthly_credit_release: int


class CustomerPlanResponse(BaseModel):
    id: str
    name: str
    monthly_credits: int
    price_cents: int
    price_usd: float
    concurrency_limit: int = 1
    prices: list[CustomerPlanPriceResponse] = Field(default_factory=list)


class CustomerConcurrencyResponse(BaseModel):
    concurrency_limit: int
    active_jobs: int

