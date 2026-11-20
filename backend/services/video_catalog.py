from dataclasses import dataclass

from backend.config import settings
from backend.providers.model import VideoModel
from backend.providers.registry import get_model, list_models


@dataclass(frozen=True)
class PublicVideoOption:
    mode: str
    provider: str
    model: str
    name: str
    durations_seconds: tuple[int, ...]
    supported_resolutions: tuple[str, ...] = ()
    supported_aspect_ratios: tuple[str, ...] = ()
    supports_audio: bool = False
    enabled: bool = True
    unavailable_reason: str | None = None
    pricing_source: str | None = None


def _options_for_model(
    model: VideoModel,
) -> list[PublicVideoOption]:
    options = []
    model_id_t2v = model.fal_model_id or (model.name if model.provider != "fal" else None)
    if model.supports_text_to_video and model_id_t2v:
        options.append(
            PublicVideoOption(
                mode="text-to-video",
                provider=model.provider,
                model=model_id_t2v,
                name=model.name,
                durations_seconds=(
                    model.supported_durations
                    or (settings.DEFAULT_VIDEO_DURATION,)
                ),
                supported_resolutions=model.supported_resolutions,
                supported_aspect_ratios=model.supported_aspect_ratios,
                supports_audio=model.supports_audio,
                enabled=model.enabled,
                unavailable_reason=model.availability_reason,
            )
        )
    model_id_i2v = model.fal_image_model_id or (model.name if model.provider != "fal" else None)
    if model.supports_image_to_video and model_id_i2v:
        options.append(
            PublicVideoOption(
                mode="image-to-video",
                provider=model.provider,
                model=model_id_i2v,
                name=model.name,
                durations_seconds=(
                    model.supported_durations
                    or (settings.DEFAULT_VIDEO_DURATION,)
                ),
                supported_resolutions=model.supported_resolutions,
                supported_aspect_ratios=model.supported_aspect_ratios,
                supports_audio=model.supports_audio,
                enabled=model.enabled,
                unavailable_reason=model.availability_reason,
            )
        )
    return options


_EXPLICIT_DISABLED_MODELS = frozenset({
    "veo-3.1-standard",
    "veo",
    "seedance",
})

def get_catalog_video_options() -> tuple[PublicVideoOption, ...]:
    return tuple(
        option
        for model in list_models()
        if model.name not in _EXPLICIT_DISABLED_MODELS
        for option in _options_for_model(model)
    )


def get_disabled_video_options() -> tuple[PublicVideoOption, ...]:
    return tuple(
        option
        for model in list_models()
        if model.name in _EXPLICIT_DISABLED_MODELS
        for option in _options_for_model(model)
    )


VIDEO_OPTIONS = get_catalog_video_options()
DISABLED_VIDEO_OPTIONS = get_disabled_video_options()
