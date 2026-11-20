from pathlib import Path
import logging

from huggingface_hub import InferenceClient

from backend.config import settings
from backend.providers.base import VideoProvider
from backend.providers.exceptions import (
    VideoProviderError,
    VideoProviderQuotaError,
    VideoProviderTimeoutError,
    VideoProviderUnavailableError,
)
from backend.providers.model import VideoModel


logger = logging.getLogger(__name__)


class HuggingFaceVideoProvider(VideoProvider):
    """
    Hugging Face video-generation provider.

    Uses Hugging Face Inference Providers for
    text-to-video generation.

    Current default provider:
        fal-ai

    Current default model:
        Wan-AI/Wan2.2-TI2V-5B
    """

    def __init__(self, model: VideoModel | None = None):

        # -----------------------------------------
        # Configuration
        # -----------------------------------------

        self.provider_name = (
            settings.HF_VIDEO_PROVIDER
        )

        self.model = (
            model.name
            if model is not None
            else settings.HF_VIDEO_MODEL
        )

        self.token = (
            settings.HF_TOKEN
        )

        # -----------------------------------------
        # Validate configuration
        # -----------------------------------------

        if not self.token:

            raise VideoProviderError(
                "HF_TOKEN is not configured."
            )

        if not self.provider_name:

            raise VideoProviderError(
                "HF_VIDEO_PROVIDER is not configured."
            )

        if not self.model:

            raise VideoProviderError(
                "HF_VIDEO_MODEL is not configured."
            )

        logger.info(
            "Initializing Hugging Face video provider "
            "provider=%s model=%s",
            self.provider_name,
            self.model,
        )

        # -----------------------------------------
        # Hugging Face client
        # -----------------------------------------

        self.client = InferenceClient(
            provider=self.provider_name,
            api_key=self.token,
        )

    # =================================================
    # GENERATE VIDEO
    # =================================================

    def generate(
        self,
        prompt: str,
        output_path: str,
        *,
        duration_seconds: float | None = None,
        generation_settings: dict | None = None,
        on_provider_request=None,
    ) -> str:
        """
        Generate a video from a text prompt.

        Args:
            prompt:
                Text description of the video.

            output_path:
                Destination path for the generated MP4.

        Returns:
            Path to the generated MP4 file.

        Raises:
            VideoProviderQuotaError:
                Provider credits/quota exhausted.

            VideoProviderTimeoutError:
                Provider request timed out.

            VideoProviderUnavailableError:
                Provider temporarily unavailable.

            VideoProviderError:
                Other provider failures.
        """

        # -----------------------------------------
        # Validate prompt
        # -----------------------------------------

        if not prompt or not prompt.strip():

            raise ValueError(
                "Video prompt cannot be empty."
            )

        prompt = prompt.strip()

        # -----------------------------------------
        # Prepare output path
        # -----------------------------------------

        output = Path(
            output_path
        )

        output.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        logger.info(
            "Starting Hugging Face video generation "
            "job model=%s provider=%s",
            self.model,
            self.provider_name,
        )

        try:

            # -------------------------------------
            # Call Hugging Face
            # -------------------------------------

            video_bytes = (
                self.client.text_to_video(
                    prompt,
                    model=self.model,
                )
            )

            # -------------------------------------
            # Validate response
            # -------------------------------------

            if video_bytes is None:

                raise VideoProviderError(
                    "Hugging Face returned no video."
                )

            if not isinstance(
                video_bytes,
                bytes,
            ):

                raise VideoProviderError(
                    "Hugging Face returned an "
                    "unexpected response type."
                )

            if len(video_bytes) == 0:

                raise VideoProviderError(
                    "Hugging Face returned an empty video."
                )

            # -------------------------------------
            # Save video
            # -------------------------------------

            output.write_bytes(
                video_bytes
            )

            # -------------------------------------
            # Verify file
            # -------------------------------------

            if not output.exists():

                raise VideoProviderError(
                    "Generated video file "
                    "was not created."
                )

            file_size = (
                output.stat().st_size
            )

            if file_size <= 0:

                raise VideoProviderError(
                    "Generated video file is empty."
                )

            logger.info(
                "Hugging Face video generated "
                "successfully: %s (%d bytes)",
                output,
                file_size,
            )

            return str(output)

        except (
            VideoProviderQuotaError,
            VideoProviderTimeoutError,
            VideoProviderUnavailableError,
        ):
            # -------------------------------------
            # Preserve already-classified errors
            # -------------------------------------

            raise

        except VideoProviderError:
            # -------------------------------------
            # Preserve application provider errors
            # -------------------------------------

            raise

        except Exception as error:

            # -------------------------------------
            # Convert external provider errors
            # -------------------------------------

            self._handle_provider_error(
                error
            )

            # Defensive fallback.
            raise VideoProviderError(
                f"Video provider failed: {error}"
            ) from error

    # =================================================
    # ERROR CLASSIFICATION
    # =================================================

    def _handle_provider_error(
        self,
        error: Exception,
    ) -> None:
        """
        Convert external Hugging Face/provider
        exceptions into application-level exceptions.
        """

        message = str(
            error
        ).lower()

        # =========================================
        # QUOTA / BILLING
        # =========================================

        if (
            "402" in message
            or "payment required" in message
            or "quota" in message
            or "credits" in message
            or "depleted" in message
            or "monthly included" in message
            or "purchase pre-paid credits" in message
            or "billing" in message
        ):

            logger.warning(
                "Hugging Face provider quota "
                "or billing failure: %s",
                error,
            )

            raise VideoProviderQuotaError(
                "Video provider quota or credits "
                "have been exhausted."
            ) from error

        # =========================================
        # AUTHENTICATION
        # =========================================

        if (
            "401" in message
            or "unauthorized" in message
            or "invalid token" in message
            or "invalid api key" in message
            or "authentication" in message
        ):

            logger.error(
                "Hugging Face authentication failed."
            )

            raise VideoProviderError(
                "Video provider authentication failed. "
                "Please check HF_TOKEN."
            ) from error

        # =========================================
        # PERMISSION
        # =========================================

        if (
            "403" in message
            or "forbidden" in message
            or "permission denied" in message
            or "permission" in message
        ):

            logger.error(
                "Hugging Face permission failure: %s",
                error,
            )

            raise VideoProviderError(
                "Video provider permission denied. "
                "Check Hugging Face token permissions."
            ) from error

        # =========================================
        # TIMEOUT
        # =========================================

        if (
            "timeout" in message
            or "timed out" in message
            or "read timeout" in message
            or "connect timeout" in message
            or "inference timeout" in message
        ):

            logger.warning(
                "Hugging Face request timed out: %s",
                error,
            )

            raise VideoProviderTimeoutError(
                "Video provider request timed out."
            ) from error

        # =========================================
        # TEMPORARY PROVIDER FAILURE
        # =========================================

        if (
            "502" in message
            or "503" in message
            or "504" in message
            or "bad gateway" in message
            or "service unavailable" in message
            or "temporarily unavailable" in message
            or "gateway timeout" in message
            or "server error" in message
        ):

            logger.warning(
                "Hugging Face provider temporarily "
                "unavailable: %s",
                error,
            )

            raise VideoProviderUnavailableError(
                "Video provider is temporarily "
                "unavailable. Please try again later."
            ) from error

        # =========================================
        # MODEL / PROVIDER NOT FOUND
        # =========================================

        if (
            "404" in message
            or "not found" in message
            or "does not exist" in message
        ):

            logger.error(
                "Hugging Face model/provider not found: %s",
                error,
            )

            raise VideoProviderError(
                "Configured Hugging Face model or "
                "provider was not found."
            ) from error

        # =========================================
        # GENERIC FAILURE
        # =========================================

        logger.exception(
            "Unexpected Hugging Face video "
            "provider error."
        )

        raise VideoProviderError(
            f"Video provider failed: {error}"
        ) from error