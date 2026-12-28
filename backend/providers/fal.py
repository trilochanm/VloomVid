from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

# --------------------------------------------------
# Load application settings BEFORE importing fal_client
# --------------------------------------------------

from backend.config import settings


# --------------------------------------------------
# Make FAL_KEY available to fal_client
# --------------------------------------------------

if settings.FAL_KEY:
    os.environ["FAL_KEY"] = settings.FAL_KEY


# --------------------------------------------------
# Now import fal_client
# --------------------------------------------------

import fal_client

from backend.providers.base import VideoProvider
from backend.providers.model import VideoModel
from backend.providers.exceptions import (
    VideoProviderError,
    VideoProviderQuotaError,
    VideoProviderTimeoutError,
    VideoProviderUnavailableError,
)


class FalVideoProvider(VideoProvider):
    """
    Direct fal.ai video-generation provider.

    The selected VideoModel determines which
    fal.ai endpoint will be used.

    Duration handling is model-capability driven.

    Example:

        Requested 2s
            ↓
        Model supports (5, 10)
            ↓
        Request 5s from fal.ai
            ↓
        Normalize generated video to 2s
    """

    def __init__(
        self,
        model: VideoModel,
    ):
        self.model = model

        # --------------------------------------------------
        # Validate credentials
        # --------------------------------------------------

        if not settings.FAL_KEY:
            raise VideoProviderError(
                "FAL_KEY is not configured. "
                "Add FAL_KEY to the .env file."
            )

        # --------------------------------------------------
        # Ensure SDK can see the credential
        # --------------------------------------------------

        os.environ["FAL_KEY"] = settings.FAL_KEY

        # --------------------------------------------------
        # Validate provider
        # --------------------------------------------------

        if model.provider.lower() != "fal":
            raise VideoProviderError(
                f"Model '{model.name}' is configured "
                f"for provider '{model.provider}', "
                f"not 'fal'."
            )

        # --------------------------------------------------
        # Validate fal model ID
        # --------------------------------------------------

        if not model.fal_model_id:
            raise VideoProviderError(
                f"No fal.ai model ID configured "
                f"for model '{model.name}'."
            )

    # ==================================================
    # GENERATE
    # ==================================================

    def generate(
        self,
        prompt: str,
        output_path: str,
        *,
        duration_seconds: float | None = None,
        image_path: str | None = None,
        generation_settings: dict | None = None,
        on_provider_request: Callable[[str], None] | None = None,
    ) -> str:
        """
        Generate a video from a text prompt.

        Args:
            prompt:
                Text-to-video prompt.

            output_path:
                Destination MP4 path.

            duration_seconds:
                Requested application/scene duration.

                This does NOT have to be a native
                duration supported by the model.

                The provider converts it into a
                model-supported generation duration.

        Returns:
            Path to generated MP4 file.
        """

        # --------------------------------------------------
        # Validate prompt
        # --------------------------------------------------

        if not prompt or not prompt.strip():
            raise ValueError(
                "Video prompt cannot be empty."
            )

        # --------------------------------------------------
        # Validate duration
        # --------------------------------------------------

        if duration_seconds is not None:

            if duration_seconds <= 0:
                raise ValueError(
                    "duration_seconds must be greater "
                    "than zero."
                )

        image_model = (
            self.model.fal_image_model_id is not None
            and self.model.fal_model_id
            == self.model.fal_image_model_id
        )
        if image_model != (image_path is not None):
            raise ValueError(
                "An image file is required only for "
                "the configured image-to-video model."
            )

        # --------------------------------------------------
        # Prepare output path
        # --------------------------------------------------

        output = Path(output_path)

        output.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        try:

            # --------------------------------------------------
            # Ensure credential is available
            # --------------------------------------------------

            os.environ["FAL_KEY"] = (
                settings.FAL_KEY
            )

            # --------------------------------------------------
            # Build request arguments
            #
            # IMPORTANT:
            # This is now the ONLY place where the Fal
            # request arguments are constructed.
            # --------------------------------------------------

            image_url = (
                fal_client.upload_file(image_path)
                if image_path is not None
                else None
            )

            arguments = self._build_generation_arguments(
                prompt=prompt,
                duration_seconds=duration_seconds,
                image_url=image_url,
                generation_settings=generation_settings or {},
            )

            # --------------------------------------------------
            # Temporary diagnostic logging
            #
            # This prints the FINAL arguments AFTER duration
            # has been added.
            #
            # Remove these prints after the duration issue
            # has been confirmed.
            # --------------------------------------------------

        

            # --------------------------------------------------
            # Submit generation request
            # --------------------------------------------------

            result = fal_client.subscribe(
                self.model.fal_model_id,
                arguments=arguments,
                on_enqueue=on_provider_request,
            )

            # --------------------------------------------------
            # Extract generated video URL
            # --------------------------------------------------

            video_url = self._extract_video_url(
                result
            )

            if not video_url:
                raise VideoProviderError(
                    "fal.ai generation completed, "
                    "but no video URL was returned."
                )

            # --------------------------------------------------
            # Download generated video
            # --------------------------------------------------

            self._download_video(
                url=video_url,
                output=output,
            )

            # --------------------------------------------------
            # Validate generated output
            # --------------------------------------------------

            self._validate_output(
                output
            )

            return str(output)

        except VideoProviderError:
            raise

        except Exception as error:
            self._handle_provider_error(error)
            raise

    @staticmethod
    def cancel_request(
        *,
        model_id: str,
        request_id: str,
    ) -> None:
        if not model_id or not request_id:
            raise ValueError("Model ID and provider request ID are required.")
        if not settings.FAL_KEY:
            raise VideoProviderError(
                "FAL_KEY is not configured."
            )
        os.environ["FAL_KEY"] = settings.FAL_KEY
        fal_client.cancel(model_id, request_id)

    # ==================================================
    # BUILD GENERATION ARGUMENTS
    # ==================================================

    def _build_generation_arguments(
        self,
        *,
        prompt: str,
        duration_seconds: float | None,
        image_url: str | None = None,
        generation_settings: dict | None = None,
    ) -> dict:
        """
        Build the exact arguments that will be sent
        to fal.ai.

        This method does NOT call fal.ai.

        Example:

            requested 2s
                ↓
            duration = "5"

            requested 6s
                ↓
            duration = "10"
        """

        # --------------------------------------------------
        # Resolve model-native duration
        # --------------------------------------------------

        generation_duration = (
            self._resolve_generation_duration(
                duration_seconds
            )
        )

        # --------------------------------------------------
        # Base arguments
        # --------------------------------------------------

        arguments = {
            "prompt": prompt.strip(),
        }

        if image_url is not None:
            arguments["image_url"] = image_url

        settings = generation_settings or {}
        for setting, supported_values in (
            ("resolution", self.model.supported_resolutions),
            ("aspect_ratio", self.model.supported_aspect_ratios),
        ):
            selected_value = settings.get(setting)
            if supported_values:
                if selected_value not in supported_values:
                    raise ValueError(
                        f"A supported {setting.replace('_', ' ')} is required "
                        f"for model '{self.model.name}'."
                    )
                if setting == "resolution" and selected_value == "4K" and (
                    "veo" in (self.model.fal_model_id or "").lower()
                    or adapter_cfg.get("lowercase_resolution")
                ):
                    arguments[setting] = "4k"
                else:
                    arguments[setting] = selected_value
            elif selected_value is not None:
                raise ValueError(
                    f"Model '{self.model.name}' does not support {setting.replace('_', ' ')}."
                )

        adapter_cfg = getattr(self.model, "adapter_config", {}) or {}
        if "generate_audio" in settings:
            if not self.model.supports_audio:
                raise ValueError(
                    f"Model '{self.model.name}' does not support controllable audio generation."
                )
            if not adapter_cfg.get("omit_generate_audio", False):
                arguments["generate_audio"] = settings["generate_audio"]

        # --------------------------------------------------
        # Avatar / Digital-Twin configuration (HeyGen on Fal)
        # --------------------------------------------------

        fal_endpoint = (self.model.fal_model_id or "").lower()
        is_heygen_endpoint = "heygen" in fal_endpoint
        requires_avatar = (
            adapter_cfg.get("requires_avatar")
            if "requires_avatar" in adapter_cfg
            else is_heygen_endpoint
        )

        if requires_avatar:
            avatar_id = settings.get("avatar") or adapter_cfg.get("default_avatar")
            if not avatar_id:
                raise ValueError(
                    f"Model '{self.model.name}' requires an 'avatar' identifier "
                    f"in generation_settings['avatar'] or adapter_config['default_avatar']."
                )
            arguments["avatar"] = str(avatar_id).strip()

            voice_id = settings.get("voice") or adapter_cfg.get("default_voice")
            if voice_id:
                arguments["voice"] = voice_id

            if "audio_url" in settings and settings["audio_url"]:
                arguments["audio_url"] = str(settings["audio_url"]).strip()

        # --------------------------------------------------
        # Add model-native duration
        # --------------------------------------------------

        # Endpoints like HeyGen digital twins determine duration from speech/script,
        # so fixed timeline duration strings are incompatible and omitted.
        omit_duration = (
            adapter_cfg.get("omit_duration", True)
            if is_heygen_endpoint
            else adapter_cfg.get("omit_duration", False)
        )

        if generation_duration is not None and not omit_duration:
            duration_format = adapter_cfg.get("duration_format")
            if duration_format == "seconds_suffix" or "veo" in fal_endpoint:
                arguments["duration"] = f"{generation_duration}s"
            elif duration_format == "integer":
                arguments["duration"] = int(generation_duration)
            else:
                arguments["duration"] = str(
                    generation_duration
                )

        return arguments

    # ==================================================
    # RESOLVE MODEL-NATIVE DURATION
    # ==================================================

    def _resolve_generation_duration(
        self,
        duration_seconds: float | None,
    ) -> int | None:
        """
        Convert application duration into a duration
        supported by the selected video model.

        Example:

            supported = (5, 10)

            requested 2s  → 5s
            requested 3s  → 5s
            requested 5s  → 5s
            requested 6s  → 10s
            requested 8s  → 10s
            requested 10s → 10s
        """

        # --------------------------------------------------
        # No requested duration
        # --------------------------------------------------

        if duration_seconds is None:
            return None

        # --------------------------------------------------
        # Read model capability metadata
        # --------------------------------------------------

        supported = tuple(
            sorted(
                {
                    int(value)
                    for value in (
                        self.model.supported_durations
                    )
                    if value > 0
                }
            )
        )

        # --------------------------------------------------
        # No duration metadata
        #
        # Preserve backward compatibility.
        # --------------------------------------------------

        if not supported:
            return int(
                round(duration_seconds)
            )

        # --------------------------------------------------
        # Select smallest supported duration that can
        # contain the requested duration.
        # --------------------------------------------------

        for duration in supported:

            if duration >= duration_seconds:
                return duration

        # --------------------------------------------------
        # Requested duration exceeds all native
        # durations.
        #
        # Use the largest supported duration.
        #
        # Application-level max-duration validation
        # should normally prevent this situation.
        # --------------------------------------------------

        return supported[-1]

    # ==================================================
    # EXTRACT VIDEO URL
    # ==================================================

    @staticmethod
    def _extract_video_url(
        result,
    ) -> str | None:
        """
        Extract video URL from a fal.ai response.

        Handles dictionary and object-style responses.
        """

        # --------------------------------------------------
        # Dictionary response
        # --------------------------------------------------

        if isinstance(result, dict):

            video = result.get("video")

            if isinstance(video, dict):

                url = video.get("url")

                if url:
                    return str(url)

            if video is not None:

                url = getattr(
                    video,
                    "url",
                    None,
                )

                if url:
                    return str(url)

        # --------------------------------------------------
        # Object response with .video
        # --------------------------------------------------

        video = getattr(
            result,
            "video",
            None,
        )

        if video is not None:

            url = getattr(
                video,
                "url",
                None,
            )

            if url:
                return str(url)

        # --------------------------------------------------
        # Object response with .data
        # --------------------------------------------------

        data = getattr(
            result,
            "data",
            None,
        )

        if isinstance(data, dict):

            video = data.get("video")

            if isinstance(video, dict):

                url = video.get("url")

                if url:
                    return str(url)

            if video is not None:

                url = getattr(
                    video,
                    "url",
                    None,
                )

                if url:
                    return str(url)

        return None

    # ==================================================
    # DOWNLOAD VIDEO
    # ==================================================

    @staticmethod
    def _download_video(
        *,
        url: str,
        output: Path,
    ) -> None:
        """
        Download generated video from fal.ai.
        """

        try:

            with urlopen(
                url,
                timeout=300,
            ) as response:

                data = response.read()

            if not data:

                raise VideoProviderError(
                    "fal.ai returned an empty "
                    "video response."
                )

            output.write_bytes(data)

        except HTTPError as error:

            raise VideoProviderUnavailableError(
                "fal.ai video download failed "
                f"with HTTP status {error.code}."
            ) from error

        except URLError as error:

            raise VideoProviderUnavailableError(
                "Unable to download the generated "
                "video from fal.ai."
            ) from error

        except TimeoutError as error:

            raise VideoProviderTimeoutError(
                "Timed out while downloading the "
                "generated video from fal.ai."
            ) from error

    # ==================================================
    # VALIDATE OUTPUT
    # ==================================================

    @staticmethod
    def _validate_output(
        output: Path,
    ) -> None:
        """
        Verify generated video exists and is not empty.
        """

        if not output.exists():

            raise VideoProviderError(
                "fal.ai video output file "
                "was not created."
            )

        file_size = output.stat().st_size

        if file_size <= 0:

            raise VideoProviderError(
                "fal.ai generated an empty "
                "video file."
            )

    # ==================================================
    # ERROR HANDLING
    # ==================================================

    @staticmethod
    def _handle_provider_error(
        error: Exception,
    ) -> None:
        """
        Convert fal.ai errors into application-level
        provider exceptions.
        """

        message = str(error).lower()

        # --------------------------------------------------
        # Missing credentials
        # --------------------------------------------------

        if (
            "no credentials found" in message
            or "missingcredentials" in message
            or "set fal_key" in message
        ):

            raise VideoProviderError(
                "fal.ai credentials were not "
                "available to fal_client. "
                "Check FAL_KEY in .env."
            ) from error

        # --------------------------------------------------
        # Authentication
        # --------------------------------------------------

        if (
            "401" in message
            or "unauthorized" in message
            or "invalid api key" in message
            or "invalid token" in message
        ):

            raise VideoProviderError(
                "fal.ai authentication failed. "
                "Check that FAL_KEY is valid."
            ) from error

        # --------------------------------------------------
        # Permission
        # --------------------------------------------------

        if (
            "403" in message
            or "forbidden" in message
            or "permission denied" in message
        ):

            raise VideoProviderError(
                "fal.ai permission was denied."
            ) from error

        # --------------------------------------------------
        # Credits / quota
        # --------------------------------------------------

        if (
            "402" in message
            or "payment required" in message
            or "quota" in message
            or "credit" in message
            or "insufficient balance" in message
            or "insufficient funds" in message
        ):

            raise VideoProviderQuotaError(
                "fal.ai credits or quota are "
                "not available."
            ) from error

        # --------------------------------------------------
        # Rate limit
        # --------------------------------------------------

        if (
            "429" in message
            or "rate limit" in message
            or "too many requests" in message
        ):

            raise VideoProviderUnavailableError(
                "fal.ai rate limit was reached."
            ) from error

        # --------------------------------------------------
        # Timeout
        # --------------------------------------------------

        if (
            "timeout" in message
            or "timed out" in message
        ):

            raise VideoProviderTimeoutError(
                "fal.ai request timed out."
            ) from error

        # --------------------------------------------------
        # Temporary provider failure
        # --------------------------------------------------

        if (
            "500" in message
            or "502" in message
            or "503" in message
            or "504" in message
            or "service unavailable" in message
        ):

            raise VideoProviderUnavailableError(
                "fal.ai is temporarily unavailable."
            ) from error

        # --------------------------------------------------
        # Generic provider error
        # --------------------------------------------------

        raise VideoProviderError(
            "fal.ai video generation failed: "
            f"{error}"
        ) from error