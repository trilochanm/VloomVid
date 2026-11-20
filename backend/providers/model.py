from dataclasses import dataclass, field
from typing import Optional


@dataclass(frozen=True)
class VideoModel:
    """
    Metadata and capabilities of a
    video-generation model.
    """

    name: str
    provider: str

    supported_durations: tuple[int, ...] = field(
        default_factory=tuple
    )

    # ---------------------------------
    # Provider model identifier
    # ---------------------------------

    fal_model_id: Optional[str] = None
    fal_image_model_id: Optional[str] = None

    # ---------------------------------
    # Model scoring
    # ---------------------------------

    quality_score: float = 0.0
    cost_score: float = 0.0
    speed_score: float = 0.0
    resolution_score: float = 0.0
    audio_score: float = 0.0

    # ---------------------------------
    # Generation capabilities
    # ---------------------------------

    supports_text_to_video: bool = True
    supports_image_to_video: bool = False
    supports_audio: bool = False
    supports_dialogue: bool = False
    supports_reference_images: bool = False

    # ---------------------------------
    # Resolution
    # ---------------------------------

    max_resolution: Optional[str] = None

    # ---------------------------------
    # Cost
    # ---------------------------------

    price_unit: str = "second"
    price_per_unit: float = 0.0
    price_per_unit_by_resolution: tuple[tuple[str, float], ...] = field(
        default_factory=tuple
    )

    # ---------------------------------
    # Availability
    # ---------------------------------

    enabled: bool = True
    availability_reason: Optional[str] = None
    supported_resolutions: tuple[str, ...] = field(default_factory=tuple)
    supported_aspect_ratios: tuple[str, ...] = field(default_factory=tuple)
    generation_modes: tuple[str, ...] = field(default_factory=tuple)

    # ---------------------------------
    # Tags
    # ---------------------------------

    tags: tuple[str, ...] = field(
        default_factory=tuple
    )

    # ---------------------------------
    # Adapter Config
    # ---------------------------------

    adapter_config: dict = field(
        default_factory=dict
    )