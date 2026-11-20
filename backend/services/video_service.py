from pathlib import Path
from uuid import uuid4
from collections.abc import Callable

from backend.config import settings
from backend.providers.factory import (
    VideoProviderFactory,
)
from backend.providers.model import (
    VideoModel,
)
from backend.providers.router import (
    VideoModelRouter,
)


class VideoService:
    """
    Application service responsible for intelligent
    video generation.

    Supports two modes:

    1. Automatic routing
       VideoService selects the best model.

    2. Explicit model routing
       An upstream SceneRouter provides the model.

    The second mode is used by the production
    scene-generation pipeline.
    """

    def __init__(
        self,
        router: VideoModelRouter | None = None,
    ):

        self.router = (
            router
            or VideoModelRouter()
        )

    # =========================================================
    # GENERATE VIDEO
    # =========================================================

    def generate(
        self,
        prompt: str,
        *,
        model: VideoModel | None = None,
        duration_seconds: float | None = None,
        image_path: str | None = None,
        priority: str = "balanced",
        task_type: str | None = None,
        requires_audio: bool = False,
        requires_dialogue: bool = False,
        requires_image_to_video: bool = False,
        requires_reference_images: bool = False,
        preferred_resolution: str | None = None,
        budget: float | None = None,
        generation_settings: dict | None = None,
        on_provider_request: Callable[[str], None] | None = None,
        allow_fallback: bool = True,
    ) -> str:
        """
        Generate a video.

        If `model` is supplied, that exact model is used.

        If `model` is None, the VideoModelRouter automatically
        selects the best compatible model.

        This allows the service to remain backward compatible
        while supporting SceneRouter-controlled generation.
        """

        if not prompt or not prompt.strip():

            raise ValueError(
                "Video prompt cannot be empty."
            )

        # -----------------------------------------------------
        # Duration
        # -----------------------------------------------------

        generation_duration = (
            duration_seconds
            if duration_seconds is not None
            else settings.DEFAULT_VIDEO_DURATION
        )

        if generation_duration <= 0:

            raise ValueError(
                "Video duration must be greater than zero."
            )

        if image_path is not None:
            requires_image_to_video = True
            if (
                model is None
                or not model.supports_image_to_video
                or model.fal_image_model_id is not None and model.fal_image_model_id != model.fal_model_id
            ):
                raise ValueError(
                    "The selected model does not support "
                    "image-to-video generation."
                )

        # -----------------------------------------------------
        # Output path
        # -----------------------------------------------------

        filename = (
            f"video_{uuid4().hex[:12]}.mp4"
        )

        output_path = (
            Path(settings.OUTPUT_DIR)
            / filename
        )

        output_path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        # -----------------------------------------------------
        # Select model only when one was not supplied
        # -----------------------------------------------------

        selected_model = model

        if selected_model is None:

            selected_model = (
                self.router.select_model(
                    duration_seconds=(
                        generation_duration
                    ),
                    budget=budget,
                    requires_audio=(
                        requires_audio
                    ),
                    requires_dialogue=(
                        requires_dialogue
                    ),
                    requires_image_to_video=(
                        requires_image_to_video
                    ),
                    requires_reference_images=(
                        requires_reference_images
                    ),
                    preferred_resolution=(
                        preferred_resolution
                    ),
                    priority=priority,
                    task_type=task_type,
                )
            )

        # -----------------------------------------------------
        # Development override
        # -----------------------------------------------------

        provider_override = None

        if settings.VIDEO_PROVIDER.lower() == "mock":
            provider_override = "mock"

        # -----------------------------------------------------
        # Create provider
        # -----------------------------------------------------

        provider = (
            VideoProviderFactory.create(
                model=selected_model,
                provider_override=provider_override,
            )
        )

        # -----------------------------------------------------
        # Generate
        # -----------------------------------------------------

        try:

            generation_arguments = {
                "prompt": prompt.strip(),
                "output_path": str(output_path),
                "duration_seconds": generation_duration,
            }
            if image_path is not None:
                generation_arguments["image_path"] = image_path

            if (
                selected_model.provider.lower() == "fal"
                and (generation_settings is not None or on_provider_request is not None)
            ):
                generation_arguments["generation_settings"] = (
                    generation_settings or {}
                )
                generation_arguments["on_provider_request"] = on_provider_request
            result = provider.generate(**generation_arguments)

            self.router.record_success(
                selected_model.name
            )

            return result

        except Exception:

            self.router.record_failure(
                selected_model.name
            )

            if not allow_fallback:
                raise

            # -------------------------------------------------
            # If the caller explicitly selected a model,
            # perform intelligent fallback using the SAME
            # scene requirements.
            # -------------------------------------------------

            fallback_model = (
                self.router.select_fallback(
                    failed_model=(
                        selected_model.name
                    ),
                    duration_seconds=(
                        generation_duration
                    ),
                    budget=budget,
                    requires_audio=(
                        requires_audio
                    ),
                    requires_dialogue=(
                        requires_dialogue
                    ),
                    requires_image_to_video=(
                        requires_image_to_video
                    ),
                    requires_reference_images=(
                        requires_reference_images
                    ),
                    preferred_resolution=(
                        preferred_resolution
                    ),
                    priority=priority,
                    task_type=task_type,
                )
            )

            fallback_provider = (
                VideoProviderFactory.create(
                    model=fallback_model,
                    provider_override=(
                        provider_override
                    ),
                )
            )

            fallback_arguments = {
                "prompt": prompt.strip(),
                "output_path": str(output_path),
                "duration_seconds": generation_duration,
            }
            if image_path is not None:
                fallback_arguments["image_path"] = image_path
            result = fallback_provider.generate(**fallback_arguments)

            self.router.record_success(
                fallback_model.name
            )

            return result