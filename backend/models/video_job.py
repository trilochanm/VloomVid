from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Optional


class JobStatus(str, Enum):
    QUEUED = "queued"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass
class VideoJob:
    """Represents one video-generation job."""

    id: str
    prompt: str
    provider: str
    model: str
    duration_seconds: int = 5
    image_path: Optional[str] = None

    status: JobStatus = JobStatus.QUEUED

    output_path: Optional[str] = None
    error: Optional[str] = None

    created_at: datetime = field(
        default_factory=lambda: datetime.now(timezone.utc)
    )

    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    generation_settings: dict = field(default_factory=dict)
    estimated_cost_usd_micros: Optional[int] = None
    actual_cost_usd_micros: Optional[int] = None
    cost_status: str = "unavailable"
    provider_request_id: Optional[str] = None
    latency_ms: Optional[int] = None