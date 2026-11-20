"""Pydantic schemas for administrative provider and model management.

Enforces strict input validation, capability schema checking, and sanitized responses.
Secrets (API tokens, private keys) are NEVER defined or returned in any schema.
"""

from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field, field_validator


class ProviderSummary(BaseModel):
    """Sanitized metadata for a configured AI video provider."""
    id: str = Field(..., description="Stable internal provider ID (e.g. 'fal', 'heygen', 'huggingface')")
    name: str = Field(..., description="Display name for the provider")
    status: str = Field(..., description="'ready', 'unconfigured', or 'degraded'")
    has_credential: bool = Field(..., description="Indicates if required server-side credentials are present (no secret values)")
    supported_tasks: List[str] = Field(default_factory=list, description="Supported generation tasks (e.g. text-to-video)")
    description: Optional[str] = Field(None, description="Detailed provider integration information")
    is_preferred: bool = Field(False, description="Whether this is the preferred provider for its supported models")
    models_count: int = Field(0, description="Total active models available for this provider (managed + baseline)")
    managed_models_count: int = Field(0, description="Number of persisted managed models in the database")
    baseline_models_count: int = Field(0, description="Number of active baseline models from in-memory definitions")
    last_validated_at: Optional[datetime] = None


class ProviderListResponse(BaseModel):
    providers: List[ProviderSummary]


class ProviderValidationResponse(BaseModel):
    provider_id: str
    valid: bool
    status: str
    message: str
    details: Dict[str, Any] = Field(default_factory=dict)


class ManagedModelSummary(BaseModel):
    """Compact summary of a managed video model for admin inventory views."""
    id: str
    provider_id: str
    external_model_id: str
    external_image_model_id: Optional[str] = None
    display_name: str
    description: Optional[str] = None
    generation_modes: List[str]
    supported_durations: List[int]
    supported_resolutions: List[str]
    supported_aspect_ratios: List[str]
    supports_audio: bool
    supports_dialogue: bool
    supports_reference_images: bool
    pricing_type: str
    price_unit: str
    base_price_usd_micros: int
    promotional_price_usd_micros: Optional[int] = None
    promo_expires_at: Optional[datetime] = None
    is_enabled: bool
    is_archived: bool
    validation_status: str
    validation_message: Optional[str] = None
    replaced_by_model_id: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class ManagedModelDetail(ManagedModelSummary):
    """Full detail view of a managed video model, including adapter configuration and usage."""
    input_types: List[str] = Field(default_factory=lambda: ["text"])
    billing_quantity: int = 1
    rates_by_resolution: Dict[str, int] = Field(default_factory=dict)
    rates_by_audio: Dict[str, int] = Field(default_factory=dict)
    adapter_config: Dict[str, Any] = Field(default_factory=dict)
    historical_jobs_count: int = 0


class ManagedModelListResponse(BaseModel):
    items: List[ManagedModelSummary]
    total: int
    limit: int
    offset: int
    warning: Optional[str] = Field(None, description="Operational warning, such as unmigrated database table")


class CreateModelRequest(BaseModel):
    """Schema for registering a new AI video model endpoint."""
    id: str = Field(..., min_length=2, max_length=100, pattern=r"^[a-zA-Z0-9_\-\.]+$", description="Unique internal model identifier")
    provider_id: str = Field(..., min_length=2, max_length=50)
    external_model_id: str = Field(..., min_length=2, max_length=255)
    external_image_model_id: Optional[str] = Field(None, max_length=255)
    display_name: str = Field(..., min_length=2, max_length=150)
    description: Optional[str] = Field(None, max_length=1000)
    generation_modes: List[str] = Field(..., min_length=1)
    input_types: List[str] = Field(default_factory=lambda: ["text"])
    supported_durations: List[int] = Field(..., min_length=1)
    supported_resolutions: List[str] = Field(default_factory=list)
    supported_aspect_ratios: List[str] = Field(default_factory=list)
    supports_audio: bool = False
    supports_dialogue: bool = False
    supports_reference_images: bool = False
    adapter_config: Dict[str, Any] = Field(default_factory=dict)
    pricing_type: str = Field("per_second", description="'per_second', 'per_generation', 'token', 'resolution_based'")
    price_unit: str = Field("second", description="'second', 'token', 'video', 'request'")
    billing_quantity: int = Field(1, ge=1)
    base_price_usd_micros: int = Field(..., gt=0, description="Base rate in USD microcredits; must be strictly positive (> 0)")
    rates_by_resolution: Dict[str, int] = Field(default_factory=dict)
    rates_by_audio: Dict[str, int] = Field(default_factory=dict)
    promotional_price_usd_micros: Optional[int] = Field(None, gt=0)
    promo_expires_at: Optional[datetime] = None
    is_enabled: bool = True

    @field_validator("provider_id")
    @classmethod
    def validate_provider(cls, v: str) -> str:
        provider = v.strip().lower()
        if provider not in ("fal", "heygen", "huggingface", "mock"):
            raise ValueError(f"Invalid provider '{v}'. Supported providers: 'fal', 'heygen', 'huggingface', 'mock'")
        return provider

    @field_validator("base_price_usd_micros")
    @classmethod
    def validate_base_price(cls, v: int) -> int:
        if v <= 0:
            raise ValueError("Base price must be strictly greater than zero (> 0). Free or zero-price models are prohibited.")
        return v

    @field_validator("generation_modes")
    @classmethod
    def validate_modes(cls, v: List[str]) -> List[str]:
        valid_modes = {"text-to-video", "image-to-video", "reference-to-video"}
        for mode in v:
            if mode not in valid_modes:
                raise ValueError(f"Invalid generation mode '{mode}'. Supported: {sorted(valid_modes)}")
        return v

    @field_validator("supported_durations")
    @classmethod
    def validate_durations(cls, v: List[int]) -> List[int]:
        for dur in v:
            if dur <= 0:
                raise ValueError("Durations must be positive integers.")
        return sorted(list(set(v)))


class UpdateModelRequest(BaseModel):
    """Schema for updating an existing model configuration."""
    display_name: Optional[str] = Field(None, min_length=2, max_length=150)
    description: Optional[str] = Field(None, max_length=1000)
    external_model_id: Optional[str] = Field(None, min_length=2, max_length=255)
    external_image_model_id: Optional[str] = Field(None, max_length=255)
    generation_modes: Optional[List[str]] = None
    input_types: Optional[List[str]] = None
    supported_durations: Optional[List[int]] = None
    supported_resolutions: Optional[List[str]] = None
    supported_aspect_ratios: Optional[List[str]] = None
    supports_audio: Optional[bool] = None
    supports_dialogue: Optional[bool] = None
    supports_reference_images: Optional[bool] = None
    adapter_config: Optional[Dict[str, Any]] = None
    pricing_type: Optional[str] = None
    price_unit: Optional[str] = None
    billing_quantity: Optional[int] = Field(None, ge=1)
    base_price_usd_micros: Optional[int] = Field(None, gt=0)
    rates_by_resolution: Optional[Dict[str, int]] = None
    rates_by_audio: Optional[Dict[str, int]] = None
    promotional_price_usd_micros: Optional[int] = Field(None, gt=0)
    promo_expires_at: Optional[datetime] = None

    @field_validator("base_price_usd_micros")
    @classmethod
    def validate_base_price_update(cls, v: Optional[int]) -> Optional[int]:
        if v is not None and v <= 0:
            raise ValueError("Base price must be strictly greater than zero (> 0). Free or zero-price models are prohibited.")
        return v


class ToggleModelStatusRequest(BaseModel):
    is_enabled: bool
    reason: str = Field(..., min_length=3, max_length=500, description="Administrative reason for audit logging")


class ArchiveModelRequest(BaseModel):
    reason: str = Field(..., min_length=3, max_length=500, description="Administrative reason for audit logging")


class ReplaceModelRequest(BaseModel):
    replacement_model_id: str = Field(..., min_length=2, max_length=100, description="ID of the model taking over new jobs")
    reason: str = Field(..., min_length=3, max_length=500, description="Administrative reason for audit logging")


class ModelValidationResponse(BaseModel):
    model_id: str
    valid: bool
    validation_status: str
    message: str
    details: Dict[str, Any] = Field(default_factory=dict)
