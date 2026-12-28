from dataclasses import replace
from backend.config import settings
from backend.providers.model import VideoModel


VIDEO_MODELS = {
    "heygen": VideoModel(
        name="heygen",
        provider="heygen",
        supported_durations=(5, 10, 15, 30),
        quality_score=9.0,
        cost_score=9.2,
        speed_score=8.5,
        resolution_score=8.5,
        audio_score=9.5,
        supports_text_to_video=True,
        supports_image_to_video=True,
        supports_audio=True,
        supports_dialogue=True,
        supports_reference_images=False,
        max_resolution="1080p",
        supported_resolutions=("720p", "1080p"),
        supported_aspect_ratios=("16:9", "9:16"),
        generation_modes=("text-to-video", "image-to-video"),
        enabled=True,
        price_unit="second",
        price_per_unit=0.020,
        price_per_unit_by_resolution=(
            ("720p", 0.020),
            ("1080p", 0.030),
        ),
        tags=("preferred", "avatar", "dialogue", "native-audio"),
    ),

    "wan": VideoModel(
        name="wan",
        provider="fal",
        fal_model_id="fal-ai/wan-25-preview/text-to-video",
        supported_durations=(5, 10),
        quality_score=8.0,
        cost_score=9.5,
        speed_score=8.5,
        resolution_score=8.0,
        audio_score=0.0,
        supports_text_to_video=True,
        supports_image_to_video=False,
        supports_audio=False,
        supports_dialogue=False,
        supports_reference_images=False,
        max_resolution="1080p",
        supported_resolutions=("480p", "720p", "1080p"),
        supported_aspect_ratios=("16:9", "9:16", "1:1"),
        price_unit="second",
        price_per_unit=0.10,
        price_per_unit_by_resolution=(
            ("480p", 0.05),
            ("720p", 0.10),
            ("1080p", 0.15),
        ),
        tags=("budget", "workhorse", "social", "product"),
    ),
    "kling": VideoModel(
        name="kling",
        provider="fal",
        supported_durations=(5, 10),
        fal_model_id="fal-ai/kling-video/v2.5-turbo/pro/text-to-video",
        fal_image_model_id="fal-ai/kling-video/v2.5-turbo/pro/image-to-video",
        quality_score=9.0,
        cost_score=8.0,
        speed_score=8.0,
        resolution_score=9.0,
        audio_score=0.0,
        supports_text_to_video=False,
        supports_image_to_video=True,
        supports_audio=False,
        supports_dialogue=False,
        supports_reference_images=True,
        price_unit="second",
        price_per_unit=0.07,
        tags=("cinematic", "motion", "social"),
    ),
    "ovi": VideoModel(
        name="ovi",
        provider="fal",
        fal_model_id="fal-ai/ovi",
        fal_image_model_id="fal-ai/ovi/image-to-video",
        supported_durations=(5,),
        quality_score=8.8,
        cost_score=8.5,
        speed_score=7.5,
        resolution_score=8.0,
        audio_score=10.0,
        supports_text_to_video=True,
        supports_image_to_video=True,
        supports_audio=True,
        supports_dialogue=True,
        supports_reference_images=False,
        max_resolution="720p",
        supported_resolutions=(),
        supported_aspect_ratios=(),
        generation_modes=("text-to-video", "image-to-video"),
        enabled=False,
        availability_reason="This fal.ai endpoint has been deprecated and is no longer available.",
        price_unit="video",
        price_per_unit=0.20,
        tags=("audio", "dialogue", "human", "character"),
        adapter_config={
            "omit_duration": True,
            "omit_generate_audio": True,
        },
    ),
    "seedance": VideoModel(
        name="seedance",
        provider="fal",
        fal_model_id="fal-ai/bytedance/seedance/v1/pro/text-to-video",
        quality_score=9.2,
        cost_score=7.0,
        speed_score=7.5,
        resolution_score=9.5,
        audio_score=9.0,
        supports_text_to_video=True,
        supports_image_to_video=False,
        supports_audio=True,
        supports_dialogue=True,
        supports_reference_images=True,
        max_resolution="1080p",
        enabled=False,
        availability_reason=(
            "The legacy Seedance endpoint has not been verified; use Seedance 2.5."
        ),
        price_unit="second",
        price_per_unit=0.30,
        tags=("advanced", "reference", "multi-shot", "cinematic"),
    ),
    "veo": VideoModel(
        name="veo",
        provider="fal",
        fal_model_id="fal-ai/veo3",
        quality_score=9.8,
        cost_score=5.0,
        speed_score=7.0,
        resolution_score=10.0,
        audio_score=10.0,
        supports_text_to_video=True,
        supports_image_to_video=False,
        supports_audio=True,
        supports_dialogue=True,
        supports_reference_images=True,
        max_resolution="4K",
        enabled=False,
        availability_reason=(
            "The legacy Veo endpoint has not been verified."
        ),
        price_unit="second",
        price_per_unit=0.40,
        tags=("premium", "4k", "cinematic", "audio"),
    ),
    "seedance-2.5": VideoModel(
        name="seedance-2.5",
        provider="fal",
        fal_model_id="bytedance/seedance-2.5/us/text-to-video",
        fal_image_model_id=None,
        supported_durations=tuple(range(4, 31)),
        supports_text_to_video=True,
        supports_image_to_video=False,
        supports_audio=True,
        supports_dialogue=True,
        max_resolution="720p",
        supported_resolutions=("480p", "720p"),
        supported_aspect_ratios=("21:9", "16:9", "4:3", "1:1", "3:4", "9:16"),
        generation_modes=("text-to-video",),
        enabled=bool((settings.FAL_SEEDANCE_25_ENABLED and settings.FAL_KEY) or settings.VIDEO_PROVIDER.lower() == "mock"),
        availability_reason=(
            None
            if (
                (settings.FAL_SEEDANCE_25_ENABLED and settings.FAL_KEY)
                or settings.VIDEO_PROVIDER.lower() == "mock"
            )
            else (
                "FAL_KEY is not configured."
                if settings.FAL_SEEDANCE_25_ENABLED
                else "Enable FAL_SEEDANCE_25_ENABLED only after verifying account access."
            )
        ),
        price_unit="token",
        price_per_unit=0.0214,
        tags=("cinematic", "native-audio", "long-form"),
    ),
    "veo-3.1-fast": VideoModel(
        name="veo-3.1-fast",
        provider="fal",
        fal_model_id="fal-ai/veo3.1/fast",
        fal_image_model_id=None,
        supported_durations=(4, 6, 8),
        supports_text_to_video=True,
        supports_image_to_video=False,
        supports_audio=True,
        max_resolution="4K",
        supported_resolutions=("720p", "1080p", "4K"),
        supported_aspect_ratios=("16:9", "9:16"),
        generation_modes=("text-to-video",),
        enabled=bool(settings.FAL_VEO_31_FAST_ENABLED and (settings.FAL_KEY or settings.VIDEO_PROVIDER.lower() == "mock")),
        availability_reason=(
            None
            if (
                (settings.FAL_VEO_31_FAST_ENABLED and settings.FAL_KEY)
                or settings.VIDEO_PROVIDER.lower() == "mock"
            )
            else (
                "FAL_KEY is not configured."
                if settings.FAL_VEO_31_FAST_ENABLED
                else "Requires Google Veo access authorization on fal.ai (endpoint deprecates on November 17, 2026)."
            )
        ),
        price_unit="second",
        price_per_unit=0.10,
        price_per_unit_by_resolution=(("720p", 0.10), ("1080p", 0.10), ("4K", 0.30)),
        tags=("premium", "fast", "native-audio"),
        adapter_config={
            "duration_format": "seconds_suffix",
            "lowercase_resolution": True,
        },
    ),
    "veo-3.1-standard": VideoModel(
        name="veo-3.1-standard",
        provider="fal",
        fal_model_id="fal-ai/veo3.1",
        fal_image_model_id="fal-ai/veo3.1/image-to-video",
        supports_text_to_video=True,
        supports_image_to_video=True,
        supports_audio=True,
        max_resolution="4K",
        supported_resolutions=("720p", "1080p", "4K"),
        supported_aspect_ratios=("16:9", "9:16"),
        generation_modes=("text-to-video", "image-to-video"),
        enabled=False,
        availability_reason=(
            "Disabled until the endpoint request schema and account access are verified."
        ),
        price_unit="second",
        tags=("premium", "cinematic", "native-audio"),
    ),
    "heygen-video": VideoModel(
        name="heygen-video",
        provider="fal",
        fal_model_id="heygen/heygen-video/text-to-video",
        supported_durations=(5, 10, 15),
        quality_score=9.1,
        cost_score=9.0,
        speed_score=8.0,
        resolution_score=8.5,
        audio_score=9.5,
        supports_text_to_video=True,
        supports_image_to_video=False,
        supports_audio=True,
        supports_dialogue=True,
        supports_reference_images=False,
        max_resolution="720p",
        supported_resolutions=(),
        supported_aspect_ratios=("16:9", "9:16", "1:1"),
        generation_modes=("text-to-video",),
        enabled=True,
        price_unit="second",
        price_per_unit=0.034,
        tags=("cinematic", "native-audio", "dialogue", "fal"),
        adapter_config={
            "requires_avatar": False,
            "omit_duration": True,
            "omit_generate_audio": True,
        },
    ),
    "flux-3-max": VideoModel(
        name="flux-3-max",
        provider="fal",
        fal_model_id="blackforestlabs/flux-3-max/text-to-video",
        supported_durations=(5, 10),
        quality_score=9.5,
        cost_score=7.0,
        speed_score=8.5,
        resolution_score=9.0,
        audio_score=9.0,
        supports_text_to_video=True,
        supports_image_to_video=False,
        supports_audio=True,
        supports_dialogue=False,
        supports_reference_images=False,
        max_resolution="1080p",
        supported_resolutions=("720p", "1080p"),
        supported_aspect_ratios=("16:9", "9:16", "1:1"),
        generation_modes=("text-to-video",),
        enabled=True,
        price_unit="second",
        price_per_unit=0.170,
        price_per_unit_by_resolution=(
            ("720p", 0.170),
            ("1080p", 0.290),
        ),
        tags=("frontier", "native-audio", "fast", "cinematic"),
    ),
    "ltx-video": VideoModel(
        name="ltx-video",
        provider="fal",
        fal_model_id="fal-ai/ltx-2.3/text-to-video/fast",
        fal_image_model_id="fal-ai/ltx-2.3/image-to-video/fast",
        supported_durations=(6, 8, 10),
        quality_score=8.5,
        cost_score=9.5,
        speed_score=9.5,
        resolution_score=9.0,
        audio_score=8.5,
        supports_text_to_video=True,
        supports_image_to_video=True,
        supports_audio=True,
        supports_dialogue=False,
        supports_reference_images=False,
        max_resolution="1080p",
        supported_resolutions=("1080p",),
        supported_aspect_ratios=("16:9", "9:16"),
        generation_modes=("text-to-video", "image-to-video"),
        enabled=True,
        price_unit="second",
        price_per_unit=0.06,
        tags=("budget", "fast", "1080p", "native-audio", "social"),
        adapter_config={
            "duration_format": "integer",
        },
    ),
    "hailuo-02-standard": VideoModel(
        name="hailuo-02-standard",
        provider="fal",
        fal_model_id="fal-ai/minimax/hailuo-02/standard/text-to-video",
        fal_image_model_id="fal-ai/minimax/hailuo-02/standard/image-to-video",
        supported_durations=(6, 10),
        quality_score=8.6,
        cost_score=9.6,
        speed_score=8.5,
        resolution_score=8.2,
        audio_score=0.0,
        supports_text_to_video=True,
        supports_image_to_video=True,
        supports_audio=False,
        supports_dialogue=False,
        supports_reference_images=False,
        max_resolution="768p",
        supported_resolutions=(),
        supported_aspect_ratios=(),
        generation_modes=("text-to-video", "image-to-video"),
        enabled=True,
        price_unit="second",
        price_per_unit=0.045,
        tags=("budget", "hd", "social", "product"),
    ),
}


def _evaluate_model(model: VideoModel) -> VideoModel:
    if model.name == "seedance-2.5":
        is_mock = settings.VIDEO_PROVIDER.lower() == "mock"
        is_enabled = bool((settings.FAL_SEEDANCE_25_ENABLED and settings.FAL_KEY) or is_mock)
        reason = (
            None
            if is_enabled
            else (
                "FAL_KEY is not configured."
                if settings.FAL_SEEDANCE_25_ENABLED
                else "Enable FAL_SEEDANCE_25_ENABLED only after verifying account access."
            )
        )
        return replace(model, enabled=is_enabled, availability_reason=reason)
    if model.name == "veo-3.1-fast":
        is_mock = settings.VIDEO_PROVIDER.lower() == "mock"
        is_enabled = bool((settings.FAL_VEO_31_FAST_ENABLED and settings.FAL_KEY) or is_mock)
        reason = (
            None
            if is_enabled
            else (
                "FAL_KEY is not configured."
                if settings.FAL_VEO_31_FAST_ENABLED
                else "Requires Google Veo access authorization on fal.ai (endpoint deprecates on November 17, 2026)."
            )
        )
        return replace(model, enabled=is_enabled, availability_reason=reason)
    return model


def get_model(name: str) -> VideoModel:
    model_name = name.strip().lower()
    if model_name not in VIDEO_MODELS:
        raise ValueError(f"Unknown video model: {model_name}")
    return _evaluate_model(VIDEO_MODELS[model_name])


def list_models() -> list[VideoModel]:
    return [_evaluate_model(m) for m in VIDEO_MODELS.values()]
