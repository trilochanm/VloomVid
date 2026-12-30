from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field, field_validator

from backend.api.sanitizer import sanitize_diagnostic


class AdminFailedJobSummary(BaseModel):
    """Sanitized operational diagnostic summary of a failed video generation job."""

    id: str
    user_id: str
    provider: str
    model: str
    error: Optional[str] = None
    created_at: datetime
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    latency_ms: Optional[int] = None

    @field_validator("error", mode="before")
    @classmethod
    def sanitize_error(cls, v: Optional[str]) -> Optional[str]:
        return sanitize_diagnostic(v)


class AdminStudioTelemetryItem(BaseModel):
    """Operational & cost summary for a single AI studio (image, audio, avatar)."""

    total_jobs: int = 0
    completed_jobs: int = 0
    failed_jobs: int = 0
    provider_cost_usd: float = 0.0
    charged_credits: int = 0


class AdminLaunchReadiness(BaseModel):
    """Non-secret configuration readiness flags for commercial operations."""

    fal_configured: bool = False
    sarvam_configured: bool = False
    razorpay_mode: str = "unconfigured"  # "live" | "test" | "unconfigured"
    mail_configured: bool = False
    google_oauth_configured: bool = False
    welcome_credits: int = 0


class AdminMediaJobSummary(BaseModel):
    """Sanitized operational summary of an image, audio, or avatar generation job."""

    id: str
    media_type: str  # "image" | "audio" | "avatar"
    user_id: str
    provider: str
    model: str
    status: str
    detail_label: str = ""
    charged_credits: int = 0
    provider_cost_usd: float = 0.0
    latency_ms: Optional[int] = None
    error: Optional[str] = None
    created_at: datetime
    completed_at: Optional[datetime] = None

    @field_validator("error", mode="before")
    @classmethod
    def sanitize_error(cls, v: Optional[str]) -> Optional[str]:
        return sanitize_diagnostic(v)


class AdminMediaJobListResponse(BaseModel):
    items: List[AdminMediaJobSummary]
    total: int
    limit: int
    offset: int


class AdminGrantCreditsRequest(BaseModel):
    credits: int = Field(..., ge=1, le=100_000, description="Whole credits to grant (1–100,000).")
    reason: str = Field(..., min_length=5, max_length=500, description="Audit reason for granting credits.")


class AdminGrantCreditsResponse(BaseModel):
    user_id: str
    granted_credits: int
    new_balance_credits: int
    audit_log_id: str
    message: str


class AdminOverviewResponse(BaseModel):
    """Platform-level summary metrics for administrators."""

    total_users: int = Field(..., description="Total registered user accounts across all statuses.")
    active_users: int = Field(..., description="Accounts in active standing (is_active=True and status='active').")
    suspended_users: int = Field(..., description="Accounts currently suspended.")
    deactivated_users: int = Field(..., description="Accounts deactivated by customer or admin.")
    deleted_users: int = Field(..., description="Accounts anonymized/deleted following privacy workflows.")
    total_customers: int = Field(..., description="Accounts holding the 'customer' role.")
    total_admins: int = Field(..., description="Accounts holding the 'admin' role.")
    total_superadmins: int = Field(..., description="Accounts holding the 'superadmin' role.")
    pending_deletion_requests: int = Field(..., description="Account deletion requests awaiting admin review.")
    total_audit_logs: int = Field(..., description="Total recorded administrative audit events.")
    new_registrations_7d: int = Field(0, description="New user registrations created within the last 7 days.")
    new_registrations_30d: int = Field(0, description="New user registrations created within the last 30 days.")
    total_video_jobs: int = Field(0, description="Total video generation jobs recorded.")
    video_jobs_by_status: Dict[str, int] = Field(
        default_factory=dict,
        description="Video generation jobs grouped by status (queued, processing, completed, failed, cancelled).",
    )
    recent_failed_jobs: List[AdminFailedJobSummary] = Field(
        default_factory=list,
        description="Recently failed video generation jobs with safe diagnostic data.",
    )
    studio_telemetry: Dict[str, AdminStudioTelemetryItem] = Field(
        default_factory=dict,
        description="Job, credit, and provider cost telemetry for image, audio, and avatar studios.",
    )
    launch_readiness: AdminLaunchReadiness = Field(
        default_factory=AdminLaunchReadiness,
        description="Non-secret commercial readiness indicators.",
    )


class AdminUserSummary(BaseModel):
    """Sanitized user account profile for administrative management. Never exposes password hashes or credentials."""

    id: str
    email: str
    role: str
    account_status: str
    is_active: bool
    suspension_reason: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    has_password: bool
    oauth_providers: List[str] = Field(default_factory=list)


class AdminUserListResponse(BaseModel):
    """Paginated user listing for administrators."""

    items: List[AdminUserSummary]
    total: int
    limit: int
    offset: int


class AdminAuditLogEntry(BaseModel):
    """Immutable administrative audit log entry."""

    id: str
    admin_user_id: str
    target_user_id: Optional[str] = None
    action: str
    reason: str
    outcome: str
    details: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class AdminAuditLogListResponse(BaseModel):
    """Paginated administrative audit logs."""

    items: List[AdminAuditLogEntry]
    total: int
    limit: int
    offset: int


class AdminSuspendUserRequest(BaseModel):
    """Payload for administrator-initiated account suspension."""

    reason: str = Field(
        ...,
        min_length=5,
        max_length=500,
        description="Mandatory administrative justification for suspending the account.",
    )


class AdminReactivateUserRequest(BaseModel):
    """Payload for administrator-initiated account reactivation."""

    reason: Optional[str] = Field(
        default=None,
        max_length=500,
        description="Optional administrative rationale for restoring account access.",
    )


class AdminVideoJobSummary(BaseModel):
    """Sanitized video generation job summary for administrative listing."""

    id: str
    user_id: str
    provider: str
    model: str
    status: str
    duration_seconds: int
    error: Optional[str] = None
    created_at: datetime
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    latency_ms: Optional[int] = None
    cost_status: str = "unavailable"

    @field_validator("error", mode="before")
    @classmethod
    def sanitize_error(cls, v: Optional[str]) -> Optional[str]:
        return sanitize_diagnostic(v)


class AdminVideoJobListResponse(BaseModel):
    """Paginated list of video generation jobs for administrators."""

    items: List[AdminVideoJobSummary]
    total: int
    limit: int
    offset: int


class AdminVideoJobDetail(BaseModel):
    """Safe, detailed operational metadata for a single video generation job."""

    id: str
    user_id: str
    provider: str
    model: str
    status: str
    duration_seconds: int
    error: Optional[str] = None
    cost_status: str = "unavailable"
    estimated_cost_usd_micros: Optional[int] = None
    actual_cost_usd_micros: Optional[int] = None
    latency_ms: Optional[int] = None
    provider_request_id: Optional[str] = None
    created_at: datetime
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None

    @field_validator("error", "provider_request_id", mode="before")
    @classmethod
    def sanitize_diagnostics(cls, v: Optional[str]) -> Optional[str]:
        return sanitize_diagnostic(v)


